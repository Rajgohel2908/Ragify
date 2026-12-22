"use client";

import React from "react";

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  error?: boolean;
}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ error = false, className = "", ...props }, ref) => {
    return (
      <input
        ref={ref}
        className={`w-full h-10 px-3.5 rounded-[10px] bg-input border text-[16px] sm:text-sm text-fg placeholder:text-faint focus:outline-none transition-colors duration-150 ${
          error
            ? "border-crimson focus:border-crimson"
            : "border-graphite focus:border-primary"
        } ${className}`}
        {...props}
      />
    );
  }
);

Input.displayName = "Input";
export default Input;
