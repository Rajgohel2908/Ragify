import React from "react";

export interface PanelProps extends React.HTMLAttributes<HTMLDivElement> {
  padding?: "none" | "sm" | "md" | "lg";
}

const PADDING_CLASSES = {
  none: "",
  sm: "p-4",
  md: "p-5",
  lg: "p-6",
};

export function Panel({
  padding = "md",
  className = "",
  children,
  ...props
}: PanelProps) {
  return (
    <div
      className={`rounded-[14px] border border-graphite bg-card ${PADDING_CLASSES[padding]} ${className}`}
      {...props}
    >
      {children}
    </div>
  );
}

export default Panel;
