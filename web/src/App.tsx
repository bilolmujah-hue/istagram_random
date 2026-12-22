import { MotionConfig } from "framer-motion";
import { useEffect } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { Drum } from "./components/Drum";
import { FullscreenButton } from "./components/FullscreenButton";
import { ToastProvider } from "./components/ui";
import { inTelegram, tg } from "./lib/tg";
import { Admin } from "./screens/Admin";
import { AnalysisScreen } from "./screens/Analysis";
import { Comments, ZeroLikes } from "./screens/Comments";
import { History } from "./screens/History";
import { Home } from "./screens/Home";
import { Outside } from "./screens/Outside";
import { PublicResult, Result } from "./screens/Result";

function Navigation() {
  const { pathname, key } = useLocation();
  const go = useNavigate();
  useEffect(() => {
    scrollTo(0, 0);
  }, [pathname]);
  useEffect(() => {
    const app = tg();
    if (!inTelegram() || !app!.isVersionAtLeast("6.1")) return;
    if (pathname === "/") { app!.BackButton.hide(); return; }
    // Botdagi tugma to'g'ridan-to'g'ri ichki sahifani ochsa, orqaga = bosh sahifa
    const back = () => ((history.state?.idx ?? 0) > 0 ? go(-1) : go("/", { replace: true }));
    app!.BackButton.show();
    app!.BackButton.onClick(back);
    return () => app!.BackButton.offClick(back);
  }, [pathname, key]);
  return null;
}

export function App() {
  const publicPage = useLocation().pathname.startsWith("/r/");
  return (
    <MotionConfig reducedMotion="user">
      <ToastProvider>
        <Drum />
        {publicPage || inTelegram() ? (
          <div className="shell">
            <Navigation />
            <FullscreenButton />
            <Routes>
              <Route path="/" element={<Home />} />
              <Route path="/a/:id" element={<AnalysisScreen />} />
              <Route path="/a/:id/comments" element={<Comments />} />
              <Route path="/a/:id/zero" element={<ZeroLikes />} />
              <Route path="/d/:id" element={<Result />} />
              <Route path="/r/:id" element={<PublicResult />} />
              <Route path="/history" element={<History />} />
              <Route path="/admin" element={<Admin />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </div>
        ) : <div className="shell"><Outside /></div>}
      </ToastProvider>
    </MotionConfig>
  );
}
