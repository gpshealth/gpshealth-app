import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { type ManagedLayer, fetchAdminLayers } from "../api";
import { useCurrentUser } from "../auth";
import AddLayerForm from "../components/AddLayerForm";
import LayerCard from "../components/LayerCard";

function isWorking(status: string): boolean {
  return status === "pending" || status === "deleting";
}

/** Where an admin manages the map's layers and their sources. */
export default function LayersPage() {
  const { me, token, loading } = useCurrentUser();
  const [layers, setLayers] = useState<ManagedLayer[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Counts up to ask for the list again.
  const [refresh, setRefresh] = useState(0);

  const isAdmin = me?.role === "admin";
  const reload = () => setRefresh((count) => count + 1);

  useEffect(() => {
    if (!token || !isAdmin) return;
    const controller = new AbortController();
    fetchAdminLayers(token, controller.signal)
      .then((result) => {
        setLayers(result);
        setError(null);
      })
      .catch((cause: Error) => {
        if (cause.name !== "AbortError") setError("Could not load layers.");
      });
    return () => controller.abort();
  }, [token, isAdmin, refresh]);

  // While the worker is still busy with a layer or a source, keep checking on it.
  const working = layers?.some(
    (layer) => isWorking(layer.status) || layer.sources.some((source) => isWorking(source.status)),
  );
  useEffect(() => {
    if (!working) return;
    const timer = setTimeout(reload, 2000);
    return () => clearTimeout(timer);
  }, [working, layers]);

  if (loading || (token && !me)) {
    return (
      <div className="page">
        <h1>Layers</h1>
        <p className="lead">Checking sign-in…</p>
      </div>
    );
  }

  if (!me || !token) {
    return (
      <div className="page">
        <h1>Layers</h1>
        <p className="lead">
          <Link to="/account">Log in</Link> to use this page.
        </p>
      </div>
    );
  }

  if (!isAdmin) {
    return (
      <div className="page">
        <h1>Layers</h1>
        <p className="lead">Your account ({me.username}) is not an administrator.</p>
      </div>
    );
  }

  return (
    <div className="page">
      <h1>Layers</h1>
      <p className="lead">Map layers, the files their data comes from, and their status.</p>
      {error && <p className="layer-error">{error}</p>}
      {layers && layers.length === 0 && <p className="note">There are no layers yet.</p>}

      {layers?.map((layer) => (
        <LayerCard
          key={layer.name}
          token={token}
          layer={layer}
          onChanged={reload}
          onError={setError}
        />
      ))}

      <AddLayerForm token={token} onAdded={reload} />
    </div>
  );
}
