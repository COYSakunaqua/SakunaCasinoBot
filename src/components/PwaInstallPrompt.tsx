'use client';

import React, { useEffect, useState } from 'react';

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed'; platform: string }>;
}

interface PwaInstallControlProps {
  variant?: 'header' | 'banner';
}

export function PwaInstallControl({ variant = 'header' }: PwaInstallControlProps) {
  const [deferredPrompt, setDeferredPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [isIos, setIsIos] = useState(false);
  const [isStandalone, setIsStandalone] = useState(false);
  const [showIosGuide, setShowIosGuide] = useState(false);

  useEffect(() => {
    if (typeof window === 'undefined') return;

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
      return;
    }

    const ua = window.navigator.userAgent || '';
    const iosDevice =
      (/iPad|iPhone|iPod/.test(ua) ||
        (window.navigator.platform === 'MacIntel' && window.navigator.maxTouchPoints > 1)) &&
      !('MSStream' in window);
    setIsIos(iosDevice);

    const handleBeforeInstallPrompt = (event: Event) => {
      event.preventDefault();
      setDeferredPrompt(event as BeforeInstallPromptEvent);
    };

    const handleAppInstalled = () => {
      setIsStandalone(true);
      setDeferredPrompt(null);
      setShowIosGuide(false);
    };

    window.addEventListener('beforeinstallprompt', handleBeforeInstallPrompt);
    window.addEventListener('appinstalled', handleAppInstalled);

    return () => {
      window.removeEventListener('beforeinstallprompt', handleBeforeInstallPrompt);
      window.removeEventListener('appinstalled', handleAppInstalled);
    };
  }, []);

  if (isStandalone) return null;
  if (!deferredPrompt && !isIos) return null;

  const handleInstallClick = async () => {
    if (deferredPrompt) {
      try {
        await deferredPrompt.prompt();
        const choice = await deferredPrompt.userChoice;
        if (choice.outcome === 'accepted') {
          setDeferredPrompt(null);
        }
      } catch {
        setDeferredPrompt(null);
      }
      return;
    }

    if (isIos) {
      setShowIosGuide(true);
    }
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

      {showIosGuide && (
        <div
          className="fixed inset-0 z-50 bg-black/85 backdrop-blur-md flex items-center justify-center p-4 font-mono"
          onClick={() => setShowIosGuide(false)}
        >
          <div
            className="w-full max-w-[360px] bg-zinc-950 border border-emerald-500/40 border-l-2 border-l-emerald-400 p-4 shadow-2xl space-y-3"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-white/10 pb-2">
              <span className="text-xs font-bold text-emerald-400 tracking-wider">
                // iOS 安裝指南 (PWA)
              </span>
              <button
                type="button"
                onClick={() => setShowIosGuide(false)}
                className="px-2 py-0.5 bg-white/5 hover:bg-white/15 border border-white/15 text-[10px] text-zinc-300"
              >
                [CLOSE X]
              </button>
            </div>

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

            <button
              type="button"
              onClick={() => setShowIosGuide(false)}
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
