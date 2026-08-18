import { type ReactNode } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";

import { Logo } from "./Logo";
import { api } from "../lib/api";

type NavEntry = { to: string; label: string; icon: string; end?: boolean };

// 內容經營在前，情報是選題來源之一，收到下面的「素材」區。
const NAV_MAIN: NavEntry[] = [
  { to: "/", label: "內容行事曆", icon: "▦", end: true },
  { to: "/ideas", label: "選題庫", icon: "◇" },
  { to: "/articles", label: "文章", icon: "▤" },
  { to: "/brand", label: "品牌", icon: "◈" },
];

const NAV_SECONDARY: NavEntry[] = [
  { to: "/topics", label: "情報主題", icon: "◉" },
  { to: "/channels", label: "發布渠道", icon: "⇱" },
  { to: "/automations", label: "自動化", icon: "◑" },
  { to: "/sources", label: "情報來源", icon: "⊞" },
  { to: "/setup", label: "設定", icon: "✦" },
  { to: "/settings", label: "AI 設定", icon: "⚙" },
];

function NavItem({ to, label, icon, end }: NavEntry) {
  return (
    <NavLink to={to} end={end} className={({ isActive }) => `nav-item ${isActive ? "is-active" : ""}`}>
      <span className="nav-icon" aria-hidden>
        {icon}
      </span>
      {label}
    </NavLink>
  );
}

export default function Layout() {
  const { data: health } = useQuery({
    queryKey: ["health"],
    queryFn: api.health,
    refetchInterval: 60_000,
  });

  const usingMock = health?.ai_provider === "mock";

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brandmark">
          <Logo className="brandmark-logo" />
        </div>

        <nav className="nav">
          <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
            {NAV_MAIN.map((item) => (
              <NavItem key={item.to} {...item} />
            ))}
          </div>

          <p className="nav-group-label">素材與設定</p>
          <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
            {NAV_SECONDARY.map((item) => (
              <NavItem key={item.to} {...item} />
            ))}
          </div>
        </nav>

        <div className="sidebar-foot">
          {/* 用的是 mock 還是真模型，必須一眼看得出來 */}
          <div className="row" style={{ gap: 8 }}>
            <span className={`dot ${usingMock ? "dot-warn" : "dot-good"}`} aria-hidden />
            <span className="xs muted truncate">
              {usingMock ? "Mock 模式（未設金鑰）" : `AI：${health?.ai_provider ?? "…"}`}
            </span>
          </div>
        </div>
      </aside>

      <nav className="mobile-nav">
        {[...NAV_MAIN, NAV_SECONDARY[0]].map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            className={({ isActive }) => (isActive ? "is-active" : "")}
          >
            <span aria-hidden>{item.icon}</span>
            {item.label}
          </NavLink>
        ))}
      </nav>

      <main className="main">
        <Outlet />
      </main>
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <header className="page-header">
      <div className="grow">
        <h1 className="h1">{title}</h1>
        {subtitle && (
          <p className="sm muted" style={{ marginTop: 4 }}>
            {subtitle}
          </p>
        )}
      </div>
      {actions && (
        <div className="row row-wrap" style={{ gap: 8 }}>
          {actions}
        </div>
      )}
    </header>
  );
}
