import { Navigate, Route, Routes } from "react-router-dom";

import NavBar from "./components/NavBar";
import AboutPage from "./pages/AboutPage";
import AccountPage from "./pages/AccountPage";
import LayersPage from "./pages/LayersPage";
import MapPage from "./pages/MapPage";

export default function App() {
  return (
    <>
      <NavBar />
      <main>
        <Routes>
          <Route path="/" element={<Navigate to="/map" replace />} />
          <Route path="/map" element={<MapPage />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="/account" element={<AccountPage />} />
          <Route path="/layers" element={<LayersPage />} />
          <Route path="*" element={<Navigate to="/map" replace />} />
        </Routes>
      </main>
    </>
  );
}
