import discord
from discord.ext import commands
from discord import app_commands
import aiosqlite
import aiohttp
import datetime

from utils.config import ODDS_API_KEY

# --- 配置區 (請填寫你的 API Key) ---
THE_ODDS_API_KEY = ODDS_API_KEY  # 替換成你的 the-odds-api key
DB_PATH = "mainbank.sqlite"             # 請確保這裡的路徑與你主系統的 DB 路徑一致
DEADLINE = datetime.datetime(2026, 6, 19, 0, 0, 0) # 封盤死線：2026年6月19日 00:00

class LastDance(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        """模組載入時，自動建立 V4 終局專屬資料表"""
        async with aiosqlite.connect(DB_PATH) as db:
            # 創世誓言注單表
            await db.execute('''
                CREATE TABLE IF NOT EXISTS genesis_pledges (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    member_id INTEGER,
                    team_name TEXT,
                    bet_amount INTEGER,
                    odds REAL,
                    potential_return INTEGER,
                    timestamp TEXT
                )
            ''')
            # 末日榮譽積分表 (Glory Points)
            await db.execute('''
                CREATE TABLE IF NOT EXISTS glory_points (
                    member_id INTEGER PRIMARY KEY,
                    points INTEGER DEFAULT 0
                )
            ''')
            await db.commit()
        print("⚽ Last Dance (V4 Doomsday) 模組與資料表已成功載入！")

    async def fetch_wc_outrights(self):
        """從 The Odds API 獲取世界盃冠軍賠率，並直接乘以 10 倍"""
        url = f"https://api.the-odds-api.com/v4/sports/soccer_fifa_world_cup/odds"
        params = {
            "apiKey": THE_ODDS_API_KEY,
            "regions": "eu", # 使用歐洲盤口 (通常最準確)
            "markets": "outrights",
            "bookmakers": "bet365,pinnacle" # 抓取具代表性的莊家
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params) as response:
                if response.status != 200:
                    return None
                
                data = await response.json()
                if not data:
                    return None
                
                # 解析賠率並乘以 10
                team_odds = {}
                bookmaker_data = data[0].get("bookmakers", [])
                if not bookmaker_data:
                    return None
                
                outcomes = bookmaker_data[0].get("markets", [])[0].get("outcomes", [])
                for outcome in outcomes:
                    team = outcome.get("name")
                    # 真實賠率 x 10 倍的極致瘋狂
                    price = outcome.get("price") * 10 
                    team_odds[team] = round(price, 2)
                    
                # 依賠率低到高排序 (熱門在前)
                return dict(sorted(team_odds.items(), key=lambda item: item[1]))

    @app_commands.command(name="pledge_odds", description="⚽ 查看世界盃終局之戰【創世誓言】10倍賠率表")
    async def pledge_odds(self, interaction: discord.Interaction):
        await interaction.response.defer()
        
        odds_data = await self.fetch_wc_outrights()
        if not odds_data:
            await interaction.followup.send("⚠️ 暫時無法獲取盤口數據，請稍後再試。", ephemeral=True)
            return

        embed = discord.Embed(
            title="🏆 V4 終局之戰：The Genesis Pledge",
            description="**全服淨資產 All-in，押中冠軍即獲 10 倍真實賠率獎金！**\n⚠️ *注意：此注單鎖倉後無法取消，6月19日 00:00 準時封盤。*",
            color=discord.Color.gold()
        )
        
        odds_text = ""
        count = 0
        for team, odds in odds_data.items():
            if count >= 20: # 只顯示前 20 大熱門/黑馬
                break
            odds_text += f"**{team}** : `x{odds}`\n"
            count += 1
            
        embed.add_field(name="🌍 國家隊 10 倍狂熱賠率表 (Top 20)", value=odds_text)
        embed.set_footer(text="使用 /pledge <隊伍名稱> <金額> 進行鎖定")
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="pledge", description="🔒 鎖定身家！押注世界盃冠軍 (每人限押2隊)")
    @app_commands.describe(team="國家隊英文名稱 (需與盤口完全一致)", amount="下注金額")
    async def pledge(self, interaction: discord.Interaction, team: str, amount: int):
        # 1. 檢查死線
        if datetime.datetime.now() >= DEADLINE:
            await interaction.response.send_message("❌ **封盤時間已過！** 創世誓言已永遠關閉。", ephemeral=True)
            return

        if amount <= 0:
            await interaction.response.send_message("❌ 金額必須大於 0。", ephemeral=True)
            return

        await interaction.response.defer()
        member_id = interaction.user.id

        async with aiosqlite.connect(DB_PATH) as db:
            # 2. 檢查是否超過 2 隊額度
            cursor = await db.execute("SELECT COUNT(*) FROM genesis_pledges WHERE member_id = ?", (member_id,))
            pledge_count = (await cursor.fetchone())[0]
            if pledge_count >= 2:
                await interaction.followup.send("❌ **名額已滿！** 你已經為兩支國家隊許下創世誓言，無法再加注。", ephemeral=True)
                return

            # 3. 檢查餘額 (讀取你截圖中的 bank 資料表)
            cursor = await db.execute("SELECT wallet FROM bank WHERE member_id = ?", (member_id,))
            user_data = await cursor.fetchone()
            
            if not user_data or user_data[0] < amount:
                await interaction.followup.send("❌ **你的錢包餘額不足！** 拿不出這麼多錢來拼命。", ephemeral=True)
                return

            # 4. 抓取 API 賠率驗證隊伍
            odds_data = await self.fetch_wc_outrights()
            if not odds_data or team not in odds_data:
                await interaction.followup.send(f"❌ 找不到隊伍 `{team}`，請使用 `/pledge_odds` 確認正確的英文拼寫。", ephemeral=True)
                return

            current_odds = odds_data[team]
            potential_return = int(amount * current_odds)

            # 5. 執行扣款與寫入注單 (Transaction)
            try:
                # 扣除 wallet 餘額
                await db.execute("UPDATE bank SET wallet = wallet - ? WHERE member_id = ?", (amount, member_id))
                # 寫入誓言紀錄
                await db.execute(
                    "INSERT INTO genesis_pledges (member_id, team_name, bet_amount, odds, potential_return, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
                    (member_id, team, amount, current_odds, potential_return, str(datetime.datetime.now()))
                )
                await db.commit()
            except Exception as e:
                await interaction.followup.send(f"⚠️ 寫入資料庫發生錯誤：{e}", ephemeral=True)
                return

        # 成功下注廣播
        embed = discord.Embed(
            title="🩸 創世誓言已鎖定 (Genesis Pledge Locked)",
            description=f"<@{member_id}> 將靈魂與財富獻給了 **{team}**！\n這筆資金將在 V5 審判日迎來它的結局。",
            color=discord.Color.dark_red()
        )
        embed.add_field(name="投入金額", value=f"**${amount:,}**", inline=True)
        embed.add_field(name="10 倍狂熱賠率", value=f"`x{current_odds}`", inline=True)
        embed.add_field(name="若奪冠可獲榮譽積分", value=f"**⭐ {potential_return:,}** Glory Points", inline=False)
        embed.set_thumbnail(url=interaction.user.display_avatar.url)
        
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="doomsday_settle", description="⚠️ [Admin] 世界盃決賽結束，啟動 V4 終局審判")
    @app_commands.describe(winning_team="世界盃冠軍隊伍名稱")
    @app_commands.checks.has_permissions(administrator=True) # 只有管理員能執行
    async def doomsday_settle(self, interaction: discord.Interaction, winning_team: str):
        await interaction.response.defer()
        
        async with aiosqlite.connect(DB_PATH) as db:
            # 1. 找出所有押中冠軍的注單
            cursor = await db.execute("SELECT member_id, potential_return FROM genesis_pledges WHERE team_name = ?", (winning_team,))
            winners = await cursor.fetchall()
            
            # 2. 發放 Glory Points
            for member_id, p_return in winners:
                # 檢查榮譽積分表是否存在該用戶，若無則建立
                await db.execute("INSERT OR IGNORE INTO glory_points (member_id, points) VALUES (?, 0)", (member_id,))
                # 加上 10 倍獎金轉化的巨額積分
                await db.execute("UPDATE glory_points SET points = points + ? WHERE member_id = ?", (p_return, member_id))
            
            await db.commit()
            
            # 3. 讀取最終 Doomsday Leaderboard 排行榜
            cursor = await db.execute("SELECT member_id, points FROM glory_points ORDER BY points DESC LIMIT 10")
            top_players = await cursor.fetchall()

        # 4. 終局全服廣播
        embed = discord.Embed(
            title="💀 V4 終局審判：THE DOOMSDAY LEADERBOARD",
            description=f"世界盃已落幕，**{winning_team}** 加冕為王！\nDiscord V4 經濟系統正式凍結。以下是將在 V5 App 獲得創世特權的倖存者：",
            color=discord.Color.purple()
        )
        
        if not top_players:
            embed.add_field(name="無人倖存", value="沒有任何人成功押中冠軍，所有 V4 財富灰飛煙滅。")
        else:
            board_text = ""
            for i, (m_id, points) in enumerate(top_players):
                if i == 0:
                    tier = "👑 V4 帝王 (SS 級創世空投)"
                elif i <= 2:
                    tier = "🛡️ 議會成員 (S 級創世空投)"
                else:
                    tier = "⚔️ 倖存大戶 (A 級啟動資金)"
                
                board_text += f"**#{i+1}** <@{m_id}> ── ⭐ {points:,} pts \n└ {tier}\n\n"
            
            embed.add_field(name="📜 創世階級榜單", value=board_text, inline=False)
            
        embed.set_footer(text="「感謝各位在 Discord 時代的參與，我們 V5 App 見。」")
        await interaction.followup.send(content="@everyone", embed=embed)

async def setup(bot):
    await bot.add_cog(LastDance(bot))