import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

import { api } from "../api/client";
import type { OutputInfo, OutputRecord, Project } from "../api/types";
import { PointCloudViewer } from "../components/PointCloudViewer";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { OUTPUT_LABELS } from "../utils/format";

export function ResultsPage() {
  const { projectId = "" } = useParams<{ projectId: string }>();
  const mapElRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const rasterLayersRef = useRef<Record<string, L.TileLayer>>({});

  const [project, setProject] = useState<Project | null>(null);
  const [outputs, setOutputs] = useState<OutputRecord[]>([]);
  const [rasterInfo, setRasterInfo] = useState<Record<string, OutputInfo>>({});
  const [tileNotice, setTileNotice] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<"map2d" | "cloud3d">("map2d");
  const [layerVisible, setLayerVisible] = useState<Record<string, boolean>>({
    orthomosaic: true,
    dsm: false,
    dtm: false,
  });
  const [opacity, setOpacity] = useState(0.85);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    setTileNotice(null);
    try {
      const [proj, outs] = await Promise.all([
        api.getProject(projectId),
        api.listOutputs(projectId),
      ]);
      setProject(proj);
      setOutputs(outs);

      const rasters = outs.filter(
        (o) => o.available && (o.output_type === "orthomosaic" || o.output_type === "dsm" || o.output_type === "dtm"),
      );
      const infoMap: Record<string, OutputInfo> = {};
      for (const r of rasters) {
        try {
          infoMap[r.output_type] = await api.getOutputInfo(r.id);
        } catch (err) {
          setTileNotice(
            err instanceof Error
              ? err.message
              : "Raster tile metadata is unavailable on this host.",
          );
        }
      }
      setRasterInfo(infoMap);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load project results.");
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    void load();
  }, [load]);

  // Create Leaflet map once on the 2D tab.
  useEffect(() => {
    if (activeTab !== "map2d" || !mapElRef.current || mapRef.current) return;

    const map = L.map(mapElRef.current).setView([33.746, 72.787], 13);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 20,
    }).addTo(map);
    L.control.scale({ metric: true, imperial: false }).addTo(map);

    if (project?.footprint_geojson?.coordinates?.[0]?.length) {
      const latLngs: L.LatLngExpression[] = project.footprint_geojson.coordinates[0].map(
        ([lon, lat]) => [lat, lon],
      );
      const poly = L.polygon(latLngs, { color: "#1a56a8", weight: 2, fillOpacity: 0.1 }).addTo(map);
      map.fitBounds(poly.getBounds(), { padding: [24, 24] });
    }

    mapRef.current = map;
    rasterLayersRef.current = {};
    return () => {
      map.remove();
      mapRef.current = null;
      rasterLayersRef.current = {};
    };
  }, [activeTab, project]);

  // Sync raster tile layers & opacity whenever toggles or opacity change.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    for (const key of ["orthomosaic", "dsm", "dtm"] as const) {
      const out = outputs.find((o) => o.output_type === key && o.available);
      const existing = rasterLayersRef.current[key];
      const shouldShow = Boolean(out && layerVisible[key] && !tileNotice);

      if (shouldShow && out) {
        if (!existing) {
          const layer = L.tileLayer(api.outputTileUrl(out.id), {
            opacity,
            maxZoom: 22,
          }).addTo(map);
          rasterLayersRef.current[key] = layer;
        } else {
          existing.setOpacity(opacity);
        }
      } else if (existing) {
        map.removeLayer(existing);
        delete rasterLayersRef.current[key];
      }
    }
  }, [outputs, layerVisible, opacity, tileNotice, activeTab]);

  if (loading) return <LoadingState message="Loading map results..." />;
  if (error) return <ErrorState message={error} onRetry={() => void load()} />;

  const unavailable = outputs.filter((o) => !o.available);
  const availableRasterTypes = ["orthomosaic", "dsm", "dtm"].filter((t) =>
    outputs.some((o) => o.output_type === t && o.available),
  );
  const pointCloudOutput = outputs.find((o) => o.output_type === "pointcloud" && o.available);
  const activeLegend =
    (layerVisible.dtm && rasterInfo.dtm?.legend_stops) ||
    (layerVisible.dsm && rasterInfo.dsm?.legend_stops) ||
    [];
  const activeLegendLabel =
    layerVisible.dtm && rasterInfo.dtm?.legend_stops?.length
      ? "DTM Elevation (m)"
      : layerVisible.dsm && rasterInfo.dsm?.legend_stops?.length
        ? "DSM Elevation (m)"
        : null;

  if (outputs.length === 0) {
    return (
      <div>
        <div className="page-header">
          <div>
            <h1 className="page-title">Results &amp; Map</h1>
            <p className="page-subtitle">{project?.name || "Project"}</p>
          </div>
        </div>
        <EmptyState
          title="No outputs produced yet"
          message="Run processing to generate maps, elevation models, and a 3D point cloud for this project."
          action={
            <Link to={`/projects/${projectId}/processing`} className="btn btn-primary">
              Check Processing Status
            </Link>
          }
        />
      </div>
    );
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Results &amp; Map</h1>
          <p className="page-subtitle">
            {project?.name} ·{" "}
            {project?.resolved_crs
              ? `Projected CRS: ${project.resolved_crs}`
              : "Scale unknown (no GPS/GCP)"}
          </p>
        </div>
        <Link to={`/projects/${projectId}/downloads`} className="btn btn-secondary">
          Open Downloads
        </Link>
      </div>

      {!project?.scale_known && (
        <div className="banner banner-warning">
          <strong>Real-world measurement disabled:</strong> This dataset does not have enough GPS
          or GCP coordinates to establish real-world scale.
        </div>
      )}

      {unavailable.map((item) => (
        <div key={item.id} className="banner banner-info">
          <strong>{OUTPUT_LABELS[item.output_type] || item.output_type} unavailable:</strong>{" "}
          {item.unavailable_reason || "Not produced by the reconstruction engine."}
        </div>
      ))}

      <div className="tab-row">
        <button
          className={`tab-btn ${activeTab === "map2d" ? "active" : ""}`}
          onClick={() => setActiveTab("map2d")}
        >
          2D Map Layers
        </button>
        <button
          className={`tab-btn ${activeTab === "cloud3d" ? "active" : ""}`}
          onClick={() => setActiveTab("cloud3d")}
        >
          3D Point Cloud
        </button>
      </div>

      {activeTab === "map2d" && (
        <div className="results-map-layout">
          <aside className="results-layer-panel" aria-label="Map layers">
            <div className="results-layer-heading">
              <p className="eyebrow">Layers</p>
              <h2>Map controls</h2>
            </div>
            <div className="results-toolbar">
              {["orthomosaic", "dsm", "dtm"].map((layerKey) => {
                const ready = availableRasterTypes.includes(layerKey);
                return (
                  <label
                    key={layerKey}
                    className="results-layer-toggle"
                    style={{ opacity: ready ? 1 : 0.5 }}
                  >
                    <input
                      type="checkbox"
                      disabled={!ready}
                      checked={Boolean(layerVisible[layerKey]) && ready}
                      onChange={() =>
                        setLayerVisible((prev) => ({ ...prev, [layerKey]: !prev[layerKey] }))
                      }
                    />
                    <span>{OUTPUT_LABELS[layerKey]}</span>
                  </label>
                );
              })}

              <label className="results-opacity">
                <span className="field-hint" style={{ margin: 0 }}>
                  Opacity ({Math.round(opacity * 100)}%)
                </span>
                <input
                  type="range"
                  min={0.1}
                  max={1}
                  step={0.05}
                  value={opacity}
                  onChange={(e) => setOpacity(Number(e.target.value))}
                />
              </label>
            </div>
          </aside>

          <div className="results-map-card">
            <div ref={mapElRef} className="map-container" />

            {activeLegendLabel && activeLegend.length > 0 && (
              <div className="results-legend">
                <div className="field-hint" style={{ marginBottom: 6 }}>
                  <strong>{activeLegendLabel}</strong>
                </div>
                <div style={{ display: "flex", gap: 14, flexWrap: "wrap", alignItems: "center" }}>
                  {activeLegend.map((stop) => (
                    <span
                      key={stop.value}
                      style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: "0.85rem" }}
                    >
                      <span
                        style={{
                          width: 14,
                          height: 14,
                          borderRadius: 3,
                          background: stop.color,
                          border: "1px solid rgba(0,0,0,0.15)",
                        }}
                      />
                      {stop.value} m
                    </span>
                  ))}
                </div>
              </div>
            )}

            {tileNotice && (
              <div className="banner banner-info" style={{ marginTop: 12, marginBottom: 0 }}>
                <strong>Raster tiles unavailable on this host:</strong> {tileNotice} You can still
                download the GeoTIFF outputs from the Downloads screen.
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === "cloud3d" &&
        (pointCloudOutput ? (
          <PointCloudViewer output={pointCloudOutput} />
        ) : (
          <div className="card state-box">
            <h3>No point cloud available</h3>
            <p>This project has not produced a point cloud output yet.</p>
          </div>
        ))}
    </div>
  );
}
