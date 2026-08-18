import { Route, Routes } from "react-router-dom";

import Layout from "./components/Layout";
import ArticleDetailPage from "./pages/ArticleDetail";
import ArticlesPage from "./pages/Articles";
import BrandPage from "./pages/Brand";
import CalendarPage from "./pages/Calendar";
import IdeasPage from "./pages/Ideas";
import AutomationsPage from "./pages/Automations";
import ChannelsPage from "./pages/Channels";
import DashboardPage from "./pages/Dashboard";
import SettingsPage from "./pages/Settings";
import SetupPage from "./pages/Setup";
import SourcesPage from "./pages/Sources";
import TopicDetailPage from "./pages/TopicDetail";
import TopicsPage from "./pages/Topics";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<CalendarPage />} />
        <Route path="ideas" element={<IdeasPage />} />
        <Route path="brand" element={<BrandPage />} />
        <Route path="intel" element={<DashboardPage />} />
        <Route path="topics" element={<TopicsPage />} />
        <Route path="topics/:id" element={<TopicDetailPage />} />
        <Route path="articles" element={<ArticlesPage />} />
        <Route path="articles/:id" element={<ArticleDetailPage />} />
        <Route path="automations" element={<AutomationsPage />} />
        <Route path="channels" element={<ChannelsPage />} />
        <Route path="sources" element={<SourcesPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="setup" element={<SetupPage />} />
      </Route>
    </Routes>
  );
}
