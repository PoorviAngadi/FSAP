import { useEffect, useState } from "react";

/** Tiny hash router: #/path?query. Works when FastAPI serves the build as static files. */
export function currentPath(): { path: string; query: URLSearchParams } {
  const raw = window.location.hash.replace(/^#/, "") || "/";
  const [path, qs] = raw.split("?");
  return { path: path || "/", query: new URLSearchParams(qs || "") };
}

export function navigate(to: string) {
  if (window.location.hash !== `#${to}`) window.location.hash = to;
}

export function useRoute() {
  const [route, setRoute] = useState(currentPath);
  useEffect(() => {
    const on = () => { setRoute(currentPath()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

/** Match "/staff/case/:id" against a path. Returns params or null. */
export function match(pattern: string, path: string): Record<string, string> | null {
  const p = pattern.split("/"), a = path.split("/");
  if (p.length !== a.length) return null;
  const out: Record<string, string> = {};
  for (let i = 0; i < p.length; i++) {
    if (p[i].startsWith(":")) out[p[i].slice(1)] = decodeURIComponent(a[i]);
    else if (p[i] !== a[i]) return null;
  }
  return out;
}
