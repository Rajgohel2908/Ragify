"use client";

import React from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export const CHART_COLORS = ["#A83E5D", "#C05272", "#D98BA1", "#8F2948", "#541B30"];

const tooltipStyle: React.CSSProperties = {
  backgroundColor: "rgb(var(--card))",
  border: "1px solid rgb(var(--border-strong))",
  borderRadius: "10px",
  color: "rgb(var(--foreground))",
  fontSize: "12px",
};

const tooltipItemStyle: React.CSSProperties = {
  color: "rgb(var(--foreground))",
};

const tooltipLabelStyle: React.CSSProperties = {
  color: "rgb(var(--secondary-foreground))",
  marginBottom: "4px",
};

export function ChartCard({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="bg-card border border-graphite rounded-card p-5 shadow-card">
      <div className="mb-4">
        <h3 className="font-heading font-semibold text-sm text-fg">{title}</h3>
        {subtitle && <p className="text-xs text-muted mt-0.5">{subtitle}</p>}
      </div>
      <div className="h-[240px] w-full">{children}</div>
    </div>
  );
}

export function QueriesLatencyChart({ data }: { data: any[] }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart data={data} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
        <defs>
          <linearGradient id="wineGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#A83E5D" stopOpacity={0.45} />
            <stop offset="95%" stopColor="#A83E5D" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke="rgb(var(--border))" />
        <XAxis dataKey="date" tick={{ fontSize: 10, fill: "rgb(var(--muted-foreground))" }} tickFormatter={(v) => v.slice(5)} />
        <YAxis yAxisId="left" tick={{ fontSize: 10, fill: "rgb(var(--muted-foreground))" }} />
        <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 10, fill: "rgb(var(--muted-foreground))" }} />
        <Tooltip contentStyle={tooltipStyle} itemStyle={tooltipItemStyle} labelStyle={tooltipLabelStyle} />
        <Legend wrapperStyle={{ fontSize: "11px" }} />
        <Area yAxisId="left" type="monotone" dataKey="queries" name="Queries" stroke="#C05272" fill="url(#wineGrad)" strokeWidth={2} />
        <Line yAxisId="right" type="monotone" dataKey="avg_latency_ms" name="Avg Latency (ms)" stroke="#D98BA1" dot={false} strokeWidth={1.8} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function RouteDonutChart({ data }: { data: { route: string; count: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <PieChart>
        <Pie
          data={data}
          dataKey="count"
          nameKey="route"
          cx="50%"
          cy="50%"
          innerRadius={56}
          outerRadius={86}
          paddingAngle={3}
        >
          {data.map((_, i) => (
            <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
          ))}
        </Pie>
        <Tooltip contentStyle={tooltipStyle} itemStyle={tooltipItemStyle} labelStyle={tooltipLabelStyle} />
        <Legend wrapperStyle={{ fontSize: "11px" }} />
      </PieChart>
    </ResponsiveContainer>
  );
}

export function StackedBarTrendChart({
  data,
  bars,
}: {
  data: any[];
  bars: { key: string; name: string; color: string }[];
}) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="rgb(var(--border))" />
        <XAxis dataKey="date" tick={{ fontSize: 10, fill: "rgb(var(--muted-foreground))" }} tickFormatter={(v) => String(v).slice(5)} />
        <YAxis tick={{ fontSize: 10, fill: "rgb(var(--muted-foreground))" }} />
        <Tooltip contentStyle={tooltipStyle} itemStyle={tooltipItemStyle} labelStyle={tooltipLabelStyle} />
        <Legend wrapperStyle={{ fontSize: "11px" }} />
        {bars.map((b) => (
          <Bar key={b.key} dataKey={b.key} name={b.name} stackId="a" fill={b.color} radius={[3, 3, 0, 0]} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

export function CategoryBarChart({
  data,
  xKey,
  yKey,
  name,
  color = "#A83E5D",
}: {
  data: any[];
  xKey: string;
  yKey: string;
  name: string;
  color?: string;
}) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="rgb(var(--border))" />
        <XAxis dataKey={xKey} tick={{ fontSize: 10, fill: "rgb(var(--muted-foreground))" }} />
        <YAxis tick={{ fontSize: 10, fill: "rgb(var(--muted-foreground))" }} />
        <Tooltip contentStyle={tooltipStyle} itemStyle={tooltipItemStyle} labelStyle={tooltipLabelStyle} />
        <Bar dataKey={yKey} name={name} fill={color} radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function DualLineChart({
  data,
  lines,
}: {
  data: any[];
  lines: { key: string; name: string; color: string }[];
}) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={data} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="rgb(var(--border))" />
        <XAxis dataKey="date" tick={{ fontSize: 10, fill: "rgb(var(--muted-foreground))" }} tickFormatter={(v) => String(v).slice(5)} />
        <YAxis tick={{ fontSize: 10, fill: "rgb(var(--muted-foreground))" }} />
        <Tooltip contentStyle={tooltipStyle} itemStyle={tooltipItemStyle} labelStyle={tooltipLabelStyle} />
        <Legend wrapperStyle={{ fontSize: "11px" }} />
        {lines.map((l) => (
          <Line key={l.key} type="monotone" dataKey={l.key} name={l.name} stroke={l.color} strokeWidth={2} dot={false} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
