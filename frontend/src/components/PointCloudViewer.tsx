import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

import { api } from "../api/client";
import type { OutputRecord, PointCloudSample } from "../api/types";
import { ErrorState, LoadingState } from "./StateViews";

interface PointCloudViewerProps {
  output: OutputRecord;
}

export function PointCloudViewer({ output }: PointCloudViewerProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [sample, setSample] = useState<PointCloudSample | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .getOutputPoints(output.id, 25000)
      .then((data) => {
        if (!cancelled) setSample(data);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : "Could not load 3D point cloud preview from the server.",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [output.id]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || !sample || sample.sampled_points === 0) return;

    const width = el.clientWidth || 800;
    const height = 460;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#0d1b2a");

    const camera = new THREE.PerspectiveCamera(60, width / height, 0.1, 10000);
    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    el.innerHTML = "";
    el.appendChild(renderer.domElement);

    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(sample.positions, 3));
    geometry.setAttribute("color", new THREE.Float32BufferAttribute(sample.colors, 3));
    geometry.computeBoundingSphere();

    const material = new THREE.PointsMaterial({ size: 0.35, vertexColors: true });
    const cloud = new THREE.Points(geometry, material);
    scene.add(cloud);

    const radius = geometry.boundingSphere?.radius || 25;
    camera.position.set(radius * 1.1, radius * 0.9, radius * 1.3);
    camera.lookAt(0, 0, 0);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.update();

    let animId = 0;
    const animate = () => {
      animId = window.requestAnimationFrame(animate);
      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    const onResize = () => {
      if (!containerRef.current) return;
      const w = containerRef.current.clientWidth || width;
      camera.aspect = w / height;
      camera.updateProjectionMatrix();
      renderer.setSize(w, height);
    };
    window.addEventListener("resize", onResize);

    return () => {
      window.removeEventListener("resize", onResize);
      window.cancelAnimationFrame(animId);
      controls.dispose();
      geometry.dispose();
      material.dispose();
      renderer.dispose();
    };
  }, [sample]);

  if (loading) {
    return <LoadingState message="Loading 3D point cloud preview..." />;
  }

  if (error) {
    return (
      <div className="card">
        <ErrorState title="3D preview unavailable on this host" message={error} />
        <div style={{ textAlign: "center", marginTop: 10 }}>
          <a className="btn btn-primary" href={api.outputDownloadUrl(output.id)}>
            Download Full {output.format.toUpperCase()} File
          </a>
        </div>
      </div>
    );
  }

  if (!sample || sample.sampled_points === 0) {
    return (
      <div className="card state-box">
        <h3>Point cloud is empty</h3>
        <p>The reconstruction output contained zero points.</p>
      </div>
    );
  }

  return (
    <div className="card">
      <div className="results-toolbar">
        <strong>
          Showing {sample.sampled_points.toLocaleString()} of {sample.total_points.toLocaleString()}{" "}
          real points
        </strong>
        <span className="field-hint" style={{ margin: 0 }}>
          Drag to orbit · Scroll to zoom · Right-drag to pan
        </span>
        <a
          className="btn btn-secondary btn-sm"
          style={{ marginLeft: "auto" }}
          href={api.outputDownloadUrl(output.id)}
        >
          Download Full {output.format.toUpperCase()}
        </a>
      </div>
      <div
        ref={containerRef}
        style={{ width: "100%", height: 460, borderRadius: 8, overflow: "hidden" }}
      />
    </div>
  );
}
