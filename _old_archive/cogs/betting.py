import discord
from discord.ext import commands
from discord import app_commands
import random
import math
import datetime
import aiohttp

from utils.config import ERR_FOOTER
from utils.helpers import get_user_data, get_display_choice

class Betting(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # 世界盃封盤死線：2026年6月19日 00:00
        self.deadline = datetime.datetime(2026, 6, 19, 0, 0, 0)
        
        # 內建備用真實賠率 (2026 世界盃最新數據 x 10倍) 
        # 解決你找不到 API Key 的問題，確保系統能立刻運作
        self.fallback_odds = {
            "Spain": 55.0, "France": 55.0, "England": 75.0, "Brazil": 90.0, 
            "Argentina": 90.0, "Portugal": 100.0, "Germany": 150.0, "Netherlands": 200.0, 
            "Uruguay": 300.0, "Italy": 350.0, "Colombia": 400.0, "USA": 450.0,
            "Mexico": 500.0, "Croatia": 600.0, "Japan": 800.0, "Morocco": 800.0, 
            "South Korea": 1000.0, "Senegal": 1200.0, "Saudi Arabia": 2500.0
        }

    # ==========================================
    # 🏆 原有系統指令區 (未更動，保持原樣)
    # ==========================================
    @app_commands.command(name="mystery_box", description="🎲 花費 $5,000 購買盲盒注單 (隨機賽事/選項/暴擊賠率)")
    async def mystery_box(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            uid = str(interaction.user.id)
            user = get_user_data(self.bot, uid)
            amt = 5000

            if user['bank'] < amt:
                return await interaction.followup.send(f"❌ 存款不足！購買盲盒需要 `${amt:,}`。{ERR_FOOTER}", ephemeral=True)

            events_res = self.bot.db.table("Events").select("*").eq("status", 0).execute()
            if not events_res.data:
                return await interaction.followup.send("❌ 目前沒有待開賽的盤口，無法抽取盲盒。", ephemeral=True)

            bets_res = self.bot.db.table("Bets").select("event_id").eq("user_id", uid).execute()
            bet_event_ids = {b['event_id'] for b in bets_res.data} if bets_res.data else set()
            
            # 過濾掉世界盃特殊盤口 (9999) 與已下注盤口
            available_events = [e for e in events_res.data if e['event_id'] not in bet_event_ids and e['event_id'] != 9999]
            
            if not available_events:
                return await interaction.followup.send("❌ 你已經在所有待開賽事中下過注了！為防止套利，盲盒暫時無法抽取。", ephemeral=True)

            event = random.choice(available_events)
            choice = random.choice(['A', 'B', 'C'])

            base_odds = event['odds_a'] if choice == 'A' else event['odds_b'] if choice == 'B' else event['odds_c']
            r = random.random()
            multiplier = round(1.5 + 3.5 * (1 - math.sqrt(r)), 2)
            final_odds = round(base_odds * multiplier, 2)
            real_event_id = event['event_id']

            new_bank = user['bank'] - amt
            new_profit = user.get('weekly_profit', 0) - amt
            new_bet_count = user.get('weekly_bet_count', 0) + 1
            
            self.bot.db.table("Users").update({
                "bank": new_bank,
                "weekly_profit": new_profit,
                "weekly_bet_count": new_bet_count
            }).eq("user_id", uid).execute()

            self.bot.db.table("Bets").insert({
                "user_id": uid,
                "event_id": real_event_id,
                "choice": choice,
                "amount": amt,
                "locked_odds": final_odds
            }).execute()

            display_choice = get_display_choice(event['title'], choice)

            embed = discord.Embed(title="🎁 盲盒注單開啟成功！", color=0x9b59b6)
            embed.add_field(name="🎯 鎖定賽事", value=f"`{event['title']}`", inline=False)
            embed.add_field(name="🚩 盲猜選項", value=f"`{display_choice}` (原賠率: {base_odds})", inline=True)
            embed.add_field(name="⚡ 暴擊倍率", value=f"`{multiplier}x`", inline=True)
            embed.add_field(name="🔥 最終賠率", value=f"`{final_odds}`", inline=True)
            embed.set_footer(text="祝你好運！此注單已同步至 /mybets")

            await interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ 系統錯誤: {e}{ERR_FOOTER}", ephemeral=True)

    @app_commands.command(name="mybets", description="查看最近的 10 筆賽事注單 (自動聚合加碼本金)")
    async def mybets(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            uid = str(interaction.user.id)
            user = get_user_data(self.bot, uid)
            bets = self.bot.db.table("Bets").select("*").eq("user_id", uid).order("bet_id", desc=True).limit(100).execute()
            
            if not bets.data:
                return await interaction.followup.send("📭 你還沒有任何下注紀錄喔！", ephemeral=True)
                
            aggregated_bets = {}
            event_order = []
            
            for bet in bets.data:
                eid = bet['event_id']
                if eid not in aggregated_bets:
                    aggregated_bets[eid] = {
                        'choice': bet['choice'],
                        'total_amount': 0,
                        'total_payout': 0
                    }
                    event_order.append(eid)
                
                aggregated_bets[eid]['total_amount'] += bet['amount']
                aggregated_bets[eid]['total_payout'] += int(bet['amount'] * bet['locked_odds'])

            embed = discord.Embed(title="📊 你的最近注單 (Top 10 賽事)", color=0x3498db)
            
            count = 0
            for eid in event_order:
                if count >= 10: break
                
                ev = self.bot.db.table("Events").select("*").eq("event_id", eid).execute()
                if ev.data:
                    event = ev.data[0]
                    agg_bet = aggregated_bets[eid]
                    status_icon = "⏳ 待開賽" if event['status'] == 0 else "結算中"
                    
                    total_amt = agg_bet['total_amount']
                    total_pay = agg_bet['total_payout'] 
                    avg_odds = round(total_pay / total_amt, 2)
                    
                    # 特殊處理世界盃盤口顯示
                    if eid == 9999:
                        display_choice = agg_bet['choice']
                        event_title = "🏆 2026 世界盃創世誓言"
                    else:
                        display_choice = get_display_choice(event['title'], agg_bet['choice'])
                        event_title = event['title']

                    result = f"預期基礎派彩: `${total_pay:,}`"
                    
                    if event['status'] == 2:
                        if agg_bet['choice'] == event.get('winning_choice'):
                            status_icon = "✅ 贏得"
                            net_profit = total_pay - total_amt
                            result = f"基礎派彩: `${total_pay:,}` | (本金淨利: `+{net_profit:,}`)"
                        else:
                            status_icon = "❌ 輸掉"
                            result = f"虧損: `-${total_amt:,}`"
                    
                    desc = f"選項: `{display_choice}` | 總本金: `${total_amt:,}` | 均賠率: `{avg_odds}`\n{result}"
                    embed.add_field(name=f"{status_icon} | {event_title}", value=desc, inline=False)
                    count += 1
            
            tax_disclaimer = "\n註: VIP 5 (含)以上玩家，贏錢結算時將自動扣除富人稅納入莊家國庫。" if user.get('daily_lvl', 1) >= 5 else ""
            embed.set_footer(text=f"提示: 若有連勝加成，將在派彩時自動外加。{tax_disclaimer}")
                    
            await interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e: await interaction.followup.send(f"❌ 讀取失敗: {e}{ERR_FOOTER}", ephemeral=True)

    @app_commands.command(name="spy", description="🕵️ 偷窺他人注單：查看指定玩家最近 10 筆已結算注單 (防範策略抄襲)")
    async def spy(self, interaction: discord.Interaction, target: discord.Member):
        await interaction.response.defer(ephemeral=True)
        try:
            target_id = str(target.id)
            bets = self.bot.db.table("Bets").select("*").eq("user_id", target_id).order("bet_id", desc=True).limit(100).execute()
            
            if not bets.data:
                return await interaction.followup.send(f"📭 {target.display_name} 還沒有任何下注紀錄喔！", ephemeral=True)
                
            aggregated_bets = {}
            event_order = []
            
            for bet in bets.data:
                eid = bet['event_id']
                if eid not in aggregated_bets:
                    aggregated_bets[eid] = {
                        'choice': bet['choice'],
                        'total_amount': 0,
                        'total_payout': 0
                    }
                    event_order.append(eid)
                
                aggregated_bets[eid]['total_amount'] += bet['amount']
                aggregated_bets[eid]['total_payout'] += int(bet['amount'] * bet['locked_odds'])

            embed = discord.Embed(title=f"🕵️ {target.display_name} 的歷史注單 (Top 10 已結算)", color=0x34495e)
            
            count = 0
            for eid in event_order:
                if count >= 10: break
                
                ev = self.bot.db.table("Events").select("*").eq("event_id", eid).eq("status", 2).execute()
                if ev.data:
                    event = ev.data[0]
                    agg_bet = aggregated_bets[eid]
                    
                    total_amt = agg_bet['total_amount']
                    total_pay = agg_bet['total_payout'] 
                    avg_odds = round(total_pay / total_amt, 2)
                    
                    if eid == 9999:
                        display_choice = agg_bet['choice']
                        event_title = "🏆 2026 世界盃創世誓言"
                    else:
                        display_choice = get_display_choice(event['title'], agg_bet['choice'])
                        event_title = event['title']
                    
                    if agg_bet['choice'] == event.get('winning_choice'):
                        status_icon = "✅ 贏得"
                        net_profit = total_pay - total_amt
                        result = f"基礎派彩: `${total_pay:,}` | (本金淨利: `+{net_profit:,}`)"
                    else:
                        status_icon = "❌ 輸掉"
                        result = f"虧損: `-${total_amt:,}`"
                    
                    desc = f"選項: `{display_choice}` | 總本金: `${total_amt:,}` | 均賠率: `{avg_odds}`\n{result}"
                    embed.add_field(name=f"{status_icon} | {event_title}", value=desc, inline=False)
                    count += 1
            
            if count == 0:
                return await interaction.followup.send(f"📭 {target.display_name} 目前的注單都在待開賽狀態，基於隱私無法偷窺！", ephemeral=True)
            
            embed.set_footer(text="提示: 待開賽與盲盒注單已自動隱藏，保護玩家策略。")
            await interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e: await interaction.followup.send(f"❌ 讀取失敗: {e}{ERR_FOOTER}", ephemeral=True)

    @app_commands.command(name="leaderboard", description="🏆 隨時查看本週純利排行榜 (個人可見)")
    async def leaderboard(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True) 
        try:
            top = self.bot.db.table("Users").select("user_id, weekly_profit").order("weekly_profit", desc=True).limit(10).execute()
            if not top.data:
                return await interaction.followup.send("📭 目前還沒有人有下注獲利紀錄。", ephemeral=True)
                
            embed = discord.Embed(title="🏆 CasinOYS 賭神週榜 (實時更新)", description="結算時間：每週一 07:05 (HKT) 自動派發至名人堂\n*只計算下注純利，不受簽到與升級影響*", color=0xe67e22)
            medals = ["🥇", "🥈", "🥉", "4.", "5.", "6.", "7.", "8.", "9.", "10."]
            
            desc_text = ""
            for i, user in enumerate(top.data):
                profit = user.get('weekly_profit', 0)
                desc_text += f"{medals[i]} <@{user['user_id']}> ─ `${profit:,}`\n\n"
                
            embed.description += f"\n\n{desc_text}"
            await interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e: await interaction.followup.send(f"❌ 讀取失敗: {e}{ERR_FOOTER}", ephemeral=True)


    # ==========================================
    # ⚽ V4 終局之戰 (The Last Dance) 特殊活動區
    # ==========================================

    @app_commands.command(name="init_worldcup", description="[Admin] 建立世界盃虛擬盤口 (為免報錯，請先執行一次)")
    @app_commands.checks.has_permissions(administrator=True)
    async def init_worldcup(self, interaction: discord.Interaction):
        """將世界盃設定為 event_id = 9999 寫入資料庫，無需建立新資料表"""
        await interaction.response.defer(ephemeral=True)
        try:
            self.bot.db.table("Events").upsert({
                "event_id": 9999,
                "title": "🏆 2026 世界盃創世誓言 (World Cup Outright)",
                "status": 0,
                "odds_a": 1.0,
                "odds_b": 1.0,
                "odds_c": 1.0,
                "winning_choice": None
            }).execute()
            await interaction.followup.send("✅ 世界盃創世盤口 (Event 9999) 註冊成功！玩家現在可以正常使用 `/pledge`。", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ 初始化失敗: {e}", ephemeral=True)

    @app_commands.command(name="pledge_odds", description="⚽ 查看世界盃終局之戰【創世誓言】10倍賠率表")
    async def pledge_odds(self, interaction: discord.Interaction):
        await interaction.response.defer()
        
        embed = discord.Embed(
            title="🏆 V4 終局之戰：The Genesis Pledge",
            description="全服淨資產 All-in，押中冠軍即獲 10 倍真實賠率獎金！\n⚠️ *注意：此注單鎖倉後無法取消，6月19日 00:00 準時封盤。*",
            color=discord.Color.gold()
        )
        
        odds_text = ""
        for team, odds in self.fallback_odds.items():
            odds_text += f"{team} : `x{odds}`\n"
            
        embed.add_field(name="🌍 國家隊 10 倍狂熱賠率表", value=odds_text)
        embed.set_footer(text="使用 /pledge <隊伍英文名稱> <金額> 進行鎖定")
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="pledge", description="🔒 鎖定身家！押注世界盃冠軍 (每人限押2隊)")
    @app_commands.describe(team="國家隊英文名稱 (需與盤口完全一致)", amount="下注金額")
    async def pledge(self, interaction: discord.Interaction, team: str, amount: int):
        if datetime.datetime.now() >= self.deadline:
            return await interaction.response.send_message("❌ 封盤時間已過！ 創世誓言已永遠關閉。", ephemeral=True)

        if amount <= 0:
            return await interaction.response.send_message("❌ 金額必須大於 0。", ephemeral=True)

        await interaction.response.defer()
        uid = str(interaction.user.id)

        try:
            # 檢查是否已達 2 隊上限 (event_id = 9999 代表世界盃)
            bets_res = self.bot.db.table("Bets").select("bet_id").eq("user_id", uid).eq("event_id", 9999).execute()
            if bets_res.data and len(bets_res.data) >= 2:
                return await interaction.followup.send("❌ 名額已滿！ 你已經為兩支國家隊許下創世誓言，無法再加注。", ephemeral=True)

            # 檢查隊伍是否存在
            if team not in self.fallback_odds:
                return await interaction.followup.send(f"❌ 找不到隊伍 `{team}`，請使用 `/pledge_odds` 確認正確拼寫 (注意大小寫)。", ephemeral=True)

            # 檢查餘額
            user = get_user_data(self.bot, uid)
            if user['bank'] < amount:
                return await interaction.followup.send("❌ 你的存款不足！ 拿不出這麼多錢來拼命。", ephemeral=True)

            current_odds = self.fallback_odds[team]
            potential_return = int(amount * current_odds)

            # 執行扣款與下注
            new_bank = user['bank'] - amount
            self.bot.db.table("Users").update({"bank": new_bank}).eq("user_id", uid).execute()
            
            # 寫入注單 (直接複用現有的 Bets 表，不弄亂資料庫)
            self.bot.db.table("Bets").insert({
                "user_id": uid,
                "event_id": 9999,
                "choice": team,
                "amount": amount,
                "locked_odds": current_odds
            }).execute()

            # 廣播成功訊息
            embed = discord.Embed(
                title="🩸 創世誓言已鎖定 (Genesis Pledge Locked)",
                description=f"<@{uid}> 將靈魂與財富獻給了 {team}！\n這筆資金將在 V5 審判日迎來它的結局。",
                color=discord.Color.dark_red()
            )
            embed.add_field(name="投入金額", value=f"${amount:,}", inline=True)
            embed.add_field(name="10 倍狂熱賠率", value=f"`x{current_odds}`", inline=True)
            embed.add_field(name="若奪冠可獲榮譽積分", value=f"⭐ {potential_return:,} Glory Points", inline=False)
            embed.set_thumbnail(url=interaction.user.display_avatar.url)
            
            await interaction.followup.send(embed=embed)

        except Exception as e:
            await interaction.followup.send(f"⚠️ 發生錯誤：{e}", ephemeral=True)

    @app_commands.command(name="glory", description="⭐ 查看目前的 V4 末日榮譽積分排行榜 (The Doomsday Leaderboard)")
    async def glory(self, interaction: discord.Interaction):
        await interaction.response.defer()
        try:
            # 從資料庫抓取前 10 名
            top = self.bot.db.table("Users").select("user_id, glory_points").gt("glory_points", 0).order("glory_points", desc=True).limit(10).execute()
            
            embed = discord.Embed(title="💀 THE DOOMSDAY LEADERBOARD (末日榮譽榜)", description="世界盃期間的所有**贏錢注單**與**創世誓言**，都將1:1轉化為 Glory Points！\n這將決定 V5 的創世空投階級，隨時都在洗牌！", color=0x9b59b6)
            
            if not top.data:
                embed.add_field(name="榜單空缺", value="目前還沒有人獲得榮譽積分，趕快去下注吧！")
            else:
                medals = ["👑 SS級", "🛡️ S級", "🛡️ S級", "⚔️ A級", "⚔️ A級", "⚔️ A級", "⚔️ A級", "⚔️ A級", "⚔️ A級", "⚔️ A級"]
                desc = ""
                for i, user in enumerate(top.data):
                    pts = user.get('glory_points', 0)
                    tier = medals[i] if i < len(medals) else "⚔️ A級"
                    desc += f"**#{i+1}** <@{user['user_id']}> ─ ⭐ **{pts:,}** pts `[{tier}]`\n\n"
                embed.description += f"\n\n{desc}"
                
            await interaction.followup.send(embed=embed)
        except Exception as e:
            await interaction.followup.send(f"❌ 讀取失敗: {e}")

    @app_commands.command(name="doomsday_settle", description="⚠️ [Admin] 世界盃決賽結束，結算並宣告 V4 終局")
    @app_commands.describe(winning_team="世界盃冠軍隊伍名稱 (英文)")
    @app_commands.checks.has_permissions(administrator=True)
    async def doomsday_settle(self, interaction: discord.Interaction, winning_team: str):
        await interaction.response.defer()
        
        try:
            # 1. 抓取所有世界盃誓言注單
            bets_res = self.bot.db.table("Bets").select("user_id, amount, locked_odds, choice").eq("event_id", 9999).execute()
            all_pledges = bets_res.data if bets_res.data else []
            
            # 2. 結算創世誓言，將 10 倍獎金直接灌入玩家的 Glory Points
            for bet in all_pledges:
                if bet['choice'] == winning_team:
                    uid = bet['user_id']
                    p_return = int(bet['amount'] * bet['locked_odds'])
                    
                    user_data = get_user_data(self.bot, uid)
                    current_glory = user_data.get('glory_points') if user_data.get('glory_points') is not None else 0
                    new_glory = current_glory + p_return
                    self.bot.db.table("Users").update({"glory_points": new_glory}).eq("user_id", uid).execute()

            # 將 Event 9999 設為已結算
            self.bot.db.table("Events").update({"status": 2, "winning_choice": winning_team}).eq("event_id", 9999).execute()

            # 3. 讀取最終 Doomsday Leaderboard 排行榜
            top_users = self.bot.db.table("Users").select("user_id, glory_points").order("glory_points", desc=True).limit(10).execute()

            embed = discord.Embed(
                title="💀 V4 終局審判：THE DOOMSDAY LEADERBOARD",
                description=f"世界盃已落幕，**{winning_team}** 加冕為王！\n10倍誓言獎金已全數發放。Discord V4 經濟系統正式凍結。以下是將在 V5 App 獲得創世特權的倖存者：",
                color=discord.Color.purple()
            )
            
            if not top_users.data:
                embed.add_field(name="無人倖存", value="沒有任何人在這場浩劫中獲得積分，所有 V4 財富灰飛煙滅。")
            else:
                board_text = ""
                for i, user in enumerate(top_users.data):
                    pts = user.get('glory_points', 0)
                    if pts == 0: continue
                    
                    if i == 0:
                        tier = "👑 V4 帝王 (SS 級創世空投)"
                    elif i <= 2:
                        tier = "🛡️ 議會成員 (S 級創世空投)"
                    else:
                        tier = "⚔️ 倖存大戶 (A 級啟動資金)"
                    
                    board_text += f"**#{i+1}** <@{user['user_id']}> ── ⭐ {pts:,} pts \n└ {tier}\n\n"
                
                embed.add_field(name="📜 創世階級榜單", value=board_text, inline=False)
                
            embed.set_footer(text="「感謝各位在 Discord 時代的參與，我們 V5 App 見。」")
            await interaction.followup.send(content="@everyone", embed=embed)

        except Exception as e:
            await interaction.followup.send(f"⚠️ 結算發生錯誤：{e}", ephemeral=True)


async def setup(bot):
    await bot.add_cog(Betting(bot))