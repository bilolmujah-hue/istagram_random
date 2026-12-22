import "@fontsource-variable/onest";
import "@fontsource-variable/unbounded";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { App } from "./App";
import { loadTelegram, setupTelegram } from "./lib/tg";
import "./styles.css";

const isPublic = location.pathname.startsWith("/r/");
if (!isPublic) await loadTelegram();
setupTelegram();
createRoot(document.getElementById("root")!).render(<BrowserRouter><App /></BrowserRouter>);
