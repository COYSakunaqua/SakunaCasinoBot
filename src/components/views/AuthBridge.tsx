// src/components/views/AuthBridge.tsx
'use client';

import React, { useRef, useState } from 'react';
import { useStore } from '@/store/useStore';
import { DebouncedButton } from '@/components/DebouncedButton';

export const AuthBridge: React.FC = () => {
  const { cachedCallsign, bindAccount, loginWithPin } = useStore();

  const [mode, setMode] = useState<'bind' | 'login'>(cachedCallsign ? 'login' : 'bind');
  const [username, setUsername] = useState<string>('');
  const [pin, setPin] = useState<string>('');
  const [bindCode, setBindCode] = useState<string>('');
  const pinInputRef = useRef<HTMLInputElement>(null);
  const bindCodeInputRef = useRef<HTMLInputElement>(null);

  // 強制只允許輸入純數字 (0-9) 並限制最多 4 碼
  const handleDigitsOnly = (val: string, setter: (v: string) => void) => {
    const digits = val.replace(/\D/g, '').slice(0, 4);
    setter(digits);
  };

  return (
    <main className="flex-1 overflow-y-auto p-5 space-y-5 font-mono text-xs flex flex-col justify-center">
      {/* Top Mode Switcher */}
      <div className="bg-black/50 border border-white/15 p-1.5 grid grid-cols-2 gap-1.5">
        <button
          type="button"
          onClick={() => {
            setMode('bind');
            setPin('');
          }}
          className={`py-2.5 text-[10px] uppercase tracking-wider border transition-colors ${
            mode === 'bind'
              ? 'bg-emerald-500/20 border-emerald-500 text-emerald-300 font-bold'
              : 'bg-white/5 border-white/10 text-zinc-400 hover:text-zinc-200'
          }`}
        >
          FIRST-TIME START
        </button>
        <button
          type="button"
          onClick={() => {
            setMode('login');
            setPin('');
          }}
          className={`py-2.5 text-[10px] uppercase tracking-wider border transition-colors ${
            mode === 'login'
              ? 'bg-emerald-500/20 border-emerald-500 text-emerald-300 font-bold'
              : 'bg-white/5 border-white/10 text-zinc-400 hover:text-zinc-200'
          }`}
        >
          RETURNING LOGIN
        </button>
      </div>

      {mode === 'bind' ? (
        /* 首次開戶：設定公開代號 + 4位數唯一數字PIN + 4位數創世碼 (全新玩家填 0000) */
        <section className="bg-black/60 backdrop-blur-md border border-white/15 border-l-2 border-l-emerald-500 p-5 space-y-4">
          <div className="space-y-1 border-b border-white/10 pb-3">
            <div className="text-xs font-bold text-zinc-100">
              FIRST-TIME REGISTRATION
            </div>
            <p className="text-[11px] text-zinc-400 leading-relaxed">
              設定公開代號與 4 位數個人 PIN 碼。舊 Discord 玩家請輸入專屬 4 位數創世碼；<strong className="text-amber-300">全新玩家請直接輸入 0000 (VIP 1 + $0 起步)</strong>。
            </p>
          </div>

          <form onSubmit={(e) => e.preventDefault()} className="space-y-3.5">
            <div className="space-y-1">
              <label className="text-[9px] uppercase tracking-widest text-zinc-400">
                1. DISPLAY USERNAME (2-20 CHARS)
              </label>
              <input
                type="text"
                maxLength={20}
                enterKeyHint="next"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && (pin.length !== 4 || bindCode.length !== 4)) {
                    e.preventDefault();
                    pinInputRef.current?.focus();
                  }
                }}
                placeholder="e.g. COYSakuna"
                className="w-full bg-zinc-900 border border-white/20 px-3 py-2.5 text-xs text-zinc-100 focus:outline-none focus:border-emerald-500"
              />
            </div>

            <div className="space-y-1">
              <label className="text-[9px] uppercase tracking-widest text-zinc-400">
                2. YOUR 4-DIGIT LOGIN PIN (NUMBERS ONLY)
              </label>
              <input
                ref={pinInputRef}
                type="tel"
                inputMode="numeric"
                pattern="[0-9]*"
                maxLength={4}
                enterKeyHint="next"
                value={pin}
                onChange={(e) => handleDigitsOnly(e.target.value, setPin)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && bindCode.length !== 4) {
                    e.preventDefault();
                    bindCodeInputRef.current?.focus();
                  }
                }}
                placeholder="0000"
                className="w-full bg-zinc-900 border border-white/20 px-3 py-2.5 text-center text-base font-extrabold tracking-[0.5em] text-emerald-300 focus:outline-none focus:border-emerald-500"
              />
            </div>

            <div className="space-y-1">
              <div className="flex items-center justify-between text-[9px] uppercase tracking-widest">
                <span className="text-zinc-400">3. 4-DIGIT GENESIS CODE</span>
                <button
                  type="button"
                  onClick={() => setBindCode('0000')}
                  className="text-amber-400 hover:underline font-bold"
                >
                  [ NEW PLAYER? TAP FOR 0000 ]
                </button>
              </div>
              <input
                ref={bindCodeInputRef}
                type="tel"
                inputMode="numeric"
                pattern="[0-9]*"
                maxLength={4}
                enterKeyHint="go"
                value={bindCode}
                onChange={(e) => handleDigitsOnly(e.target.value, setBindCode)}
                placeholder="XXXX"
                className="w-full bg-zinc-900 border border-amber-500/40 px-3 py-2.5 text-center text-base font-extrabold tracking-[0.5em] text-amber-300 focus:outline-none focus:border-amber-400"
              />
            </div>

            <DebouncedButton
              type="submit"
              disabled={
                username.trim().length < 2 ||
                pin.length !== 4 ||
                bindCode.length !== 4
              }
              onAsyncClick={() =>
                bindAccount(bindCode, username.trim(), pin)
              }
              className="w-full py-3 bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-500 text-emerald-300 text-xs font-bold uppercase tracking-widest"
            >
              START PLAYING &gt;&gt;
            </DebouncedButton>
          </form>
        </section>
      ) : (
        /* 老玩家與 Mastermind 管理員重登：全畫面只需輸入 4 位數 PIN 碼！ */
        <section className="bg-black/60 backdrop-blur-md border border-white/15 border-l-2 border-l-emerald-500 p-5 space-y-4">
          <div className="space-y-1 border-b border-white/10 pb-3">
            <div className="text-xs font-bold text-zinc-100">
              4-DIGIT PIN LOGIN
            </div>
            <p className="text-[11px] text-zinc-400">
              無需輸入代號，直接輸入你的 4 位數個人 PIN 碼即可進入。
            </p>
          </div>

          <form onSubmit={(e) => e.preventDefault()} className="space-y-4 pt-1">
            <div className="space-y-1.5">
              <label className="text-[9px] uppercase tracking-widest text-zinc-400 block text-center">
                ENTER YOUR 4-DIGIT PIN
              </label>
              <input
                type="tel"
                inputMode="numeric"
                pattern="[0-9]*"
                maxLength={4}
                enterKeyHint="go"
                autoFocus
                value={pin}
                onChange={(e) => handleDigitsOnly(e.target.value, setPin)}
                placeholder="••••"
                className="w-full bg-zinc-900 border border-white/25 px-3 py-3.5 text-center text-xl font-extrabold tracking-[0.6em] text-emerald-300 focus:outline-none focus:border-emerald-500"
              />
            </div>

            <DebouncedButton
              type="submit"
              disabled={pin.length !== 4}
              onAsyncClick={() => loginWithPin(pin)}
              className="w-full py-3 bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-500 text-emerald-300 text-xs font-bold uppercase tracking-widest"
            >
              ENTER BANK &gt;&gt;
            </DebouncedButton>
          </form>
        </section>
      )}
    </main>
  );
};