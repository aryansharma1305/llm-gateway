import type { ButtonHTMLAttributes } from "react";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger" | "ghost";
  size?: "sm" | "md";
};

export function Button({ className = "", variant = "secondary", size = "md", ...props }: ButtonProps) {
  const variants = {
    primary: "border-teal-700 bg-teal-700 text-white hover:bg-teal-800",
    secondary: "border-slate-300 bg-white text-slate-800 hover:bg-slate-50",
    danger: "border-red-200 bg-white text-red-700 hover:bg-red-50",
    ghost: "border-transparent bg-transparent text-slate-600 hover:bg-slate-100 hover:text-slate-900",
  };
  const sizes = { sm: "h-8 px-2.5 text-xs", md: "h-9 px-3 text-sm" };
  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-md border font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${variants[variant]} ${sizes[size]} ${className}`}
      {...props}
    />
  );
}
