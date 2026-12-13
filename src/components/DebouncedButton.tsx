// src/components/DebouncedButton.tsx
'use client';
import React, { useState } from 'react';

interface DebouncedButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  onAsyncClick: () => Promise<any> | void;
  cooldownMs?: number;
}

export const DebouncedButton: React.FC<DebouncedButtonProps> = ({
  onAsyncClick,
  cooldownMs = 2000,
  disabled,
  type = 'button',
  children,
  className = '',
  ...props
}) => {
  const [isLocked, setIsLocked] = useState(false);

  const handleClick = async (e: React.MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    if (isLocked || disabled) return;

    setIsLocked(true);
    try {
      await onAsyncClick();
    } finally {
      setTimeout(() => {
        setIsLocked(false);
      }, cooldownMs);
    }
  };

  return (
    <button
      {...props}
      type={type}
      onClick={handleClick}
      disabled={isLocked || disabled}
      className={`transition-all duration-200 ${
        isLocked || disabled ? 'opacity-50 cursor-not-allowed pointer-events-none' : 'active:scale-95'
      } ${className}`}
    >
      {isLocked ? '⏳ 處理中...' : children}
    </button>
  );
};