"use client";

import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { formatNumber } from "@/lib/format";

export function RequestVolumeChart({ data }: { data: Array<{ date: string; requests: number; cost_usd: string }> }) {
  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 12, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid stroke="#e2e8f0" vertical={false} />
          <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} tickFormatter={(value) => new Date(`${value}T00:00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric" })} />
          <YAxis tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} tickFormatter={formatNumber} />
          <Tooltip
            cursor={{ stroke: "#0f766e", strokeDasharray: "3 3" }}
            contentStyle={{ border: "1px solid #cbd5e1", borderRadius: 6, boxShadow: "none", fontSize: 12 }}
            formatter={(value) => [formatNumber(Number(value)), "Requests"]}
            labelFormatter={(label) => new Date(`${label}T00:00:00`).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" })}
          />
          <Area type="monotone" dataKey="requests" stroke="#0f766e" strokeWidth={2} fill="#ccfbf1" fillOpacity={0.5} activeDot={{ r: 4, fill: "#0f766e" }} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
