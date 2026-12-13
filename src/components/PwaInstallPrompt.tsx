'use client';

import React, { useEffect, useState } from 'react';

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed'; platform: string }>;
}

type PwaWindow = Window & {
  __deferredPwaPrompt?: BeforeInstallPromptEvent | null;
};

interface PwaInstallControlProps {
  variant?: 'header' | 'banner';
}

export function PwaInstallControl({ variant = 'header' }: PwaInstallControlProps) {
  const [deferredPrompt, setDeferredPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [platform, setPlatform] = useState<'ios' | 'android' | 'desktop'>('desktop');
  const [isStandalone, setIsStandalone] = useState(false);
  const [isReady, setIsReady] = useState(false);
  const [showInstallGuide, setShowInstallGuide] = useState(false);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    const pwaWin = window as PwaWindow;

    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.register('/sw.js').catch(() => {
        // Ignore registration errors in unsupported/private contexts
      });
    }

    const nav = window.navigator as Navigator & { standalone?: boolean };
    const standaloneMode =
      window.matchMedia('(display-mode: standalone)').matches ||
      Boolean(nav.standalone);

    if (standaloneMode) {
      setIsStandalone(true);
      setIsReady(true);
      return;
    }

    const ua = window.navigator.userAgent || '';
    const iosDevice =
      (/iPad|iPhone|iPod/.test(ua) ||
        (window.navigator.platform === 'MacIntel' && window.navigator.maxTouchPoints > 1)) &&
      !('MSStream' in window);
    const androidDevice = /Android/i.test(ua);

    setPlatform(iosDevice ? 'ios' : androidDevice ? 'android' : 'desktop');

    if (pwaWin.__deferredPwaPrompt) {
      setDeferredPrompt(pwaWin.__deferredPwaPrompt);
    }

    const handleBeforeInstallPrompt = (event: Event) => {
      event.preventDefault();
      const promptEvent = event as BeforeInstallPromptEvent;
      pwaWin.__deferredPwaPrompt = promptEvent;
      setDeferredPrompt(promptEvent);
    };

    const handleAppInstalled = () => {
      pwaWin.__deferredPwaPrompt = null;
      setIsStandalone(true);
      setDeferredPrompt(null);
      setShowInstallGuide(false);
    };

    window.addEventListener('beforeinstallprompt', handleBeforeInstallPrompt);
    window.addEventListener('appinstalled', handleAppInstalled);
    setIsReady(true);

    return () => {
      window.removeEventListener('beforeinstallprompt', handleBeforeInstallPrompt);
      window.removeEventListener('appinstalled', handleAppInstalled);
    };
  }, []);

  if (!isReady || isStandalone) return null;

  const handleInstallClick = async () => {
    const pwaWin = window as PwaWindow;
    const promptToUse = deferredPrompt || pwaWin.__deferredPwaPrompt || null;

    if (promptToUse) {
      try {
        await promptToUse.prompt();
        const choice = await promptToUse.userChoice;
        if (choice.outcome === 'accepted') {
          pwaWin.__deferredPwaPrompt = null;
          setDeferredPrompt(null);
          return;
        }
      } catch {
        pwaWin.__deferredPwaPrompt = null;
        setDeferredPrompt(null);
      }
    }

    setShowInstallGuide(true);
  };

  return (
    <>
      {variant === 'header' ? (
        <button
          type="button"
          onClick={handleInstallClick}
          className="px-1.5 py-0.5 bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/50 text-emerald-300 text-[10px] font-bold tracking-tight"
          title="安裝 CasinOYS App"
        >
          ⬇ APP
        </button>
      ) : (
        <div className="px-4 pb-6 pt-1 font-mono">
          <button
            type="button"
            onClick={handleInstallClick}
            className="w-full py-2.5 px-3 bg-emerald-500/10 hover:bg-emerald-500/20 border border-emerald-500/40 text-emerald-300 text-xs font-bold tracking-wider flex items-center justify-center gap-2 transition-colors"
          >
            <span>[ ⬇ 安裝 CasinOYS 到主畫面 (APP) ]</span>
          </button>
        </div>
      )}

      {showInstallGuide && (
        <div
          className="fixed inset-0 z-50 bg-black/85 backdrop-blur-md flex items-center justify-center p-4 font-mono"
          onClick={() => setShowInstallGuide(false)}
        >
          <div
            className="w-full max-w-[360px] bg-zinc-950 border border-emerald-500/40 border-l-2 border-l-emerald-400 p-4 shadow-2xl space-y-3"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-white/10 pb-2">
              <span className="text-xs font-bold text-emerald-400 tracking-wider">
                {platform === 'ios'
                  ? '// iOS 安裝指南 (PWA)'
                  : platform === 'android'
                  ? '// ANDROID 安裝指南 (PWA)'
                  : '// DESKTOP 安裝指南 (PWA)'}
              </span>
              <button
                type="button"
                onClick={() => setShowInstallGuide(false)}
                className="px-2 py-0.5 bg-white/5 hover:bg-white/15 border border-white/15 text-[10px] text-zinc-300"
              >
                [CLOSE X]
              </button>
            </div>

            {platform === 'ios' ? (
              <div className="space-y-2 text-xs text-zinc-300 leading-relaxed">
                <p className="text-[11px] text-zinc-400">
                  iOS Safari 需透過系統選單加入主畫面，完成後即可全螢幕開啟 CasinOYS：
                </p>
                <ol className="space-y-1.5 text-[11px] text-zinc-200 list-decimal list-inside bg-black/50 border border-white/10 p-3">
                  <li>
                    點擊 Safari 工具列的 <span className="text-emerald-300 font-bold">「分享」</span> 圖示（方框向上箭頭）。
                  </li>
                  <li>
                    向下滑動選單，選擇 <span className="text-emerald-300 font-bold">「加入主畫面」</span>（Add to Home Screen）。
                  </li>
                  <li>
                    點擊右上角 <span className="text-emerald-300 font-bold">「新增」</span>，即可從桌面圖示啟動獨立 App。
                  </li>
                </ol>
              </div>
            ) : platform === 'android' ? (
              <div className="space-y-2 text-xs text-zinc-300 leading-relaxed">
                <p className="text-[11px] text-zinc-400">
                  Android Chrome 安裝步驟（若從 Discord / WhatsApp 點入，請先跳出內建分頁）：
                </p>
                <ol className="space-y-1.5 text-[11px] text-zinc-200 list-decimal list-inside bg-black/50 border border-white/10 p-3">
                  <li>
                    若畫面右上角在內建分頁，請先點 <span className="text-emerald-300 font-bold">「⋮」→「在 Chrome 中開啟」</span>。
                  </li>
                  <li>
                    在正式版 Chrome 點右上角 <span className="text-emerald-300 font-bold">「⋮」→「安裝應用程式」</span>（或「加到主畫面」）。
                  </li>
                  <li>
                    若已安裝過，請直接從手機桌面圖示開啟獨立全螢幕 App。
                  </li>
                </ol>
              </div>
            ) : (
              <div className="space-y-2 text-xs text-zinc-300 leading-relaxed">
                <p className="text-[11px] text-zinc-400">
                  桌面版 Chrome / Edge 可透過網址列或右上角選單安裝為獨立視窗 App：
                </p>
                <ol className="space-y-1.5 text-[11px] text-zinc-200 list-decimal list-inside bg-black/50 border border-white/10 p-3">
                  <li>
                    點擊瀏覽器網址列右側的 <span className="text-emerald-300 font-bold">「安裝 CasinOYS」</span> 圖示。
                  </li>
                  <li>
                    或開啟右上角選單 → <span className="text-emerald-300 font-bold">「儲存並分享 / 應用程式 → 安裝 CasinOYS」</span>。
                  </li>
                </ol>
              </div>
            )}

            <button
              type="button"
              onClick={() => setShowInstallGuide(false)}
              className="w-full py-2 bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/40 text-emerald-300 text-[11px] font-bold tracking-wider"
            >
              [ 我知道了 ]
            </button>
          </div>
        </div>
      )}
    </>
  );
}
