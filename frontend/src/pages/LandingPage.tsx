import { Link } from "react-router-dom";
import { Box, Download, Layers3, Map, UploadCloud } from "lucide-react";

function MappingVisual() {
  return (
    <div className="landing-visual" aria-label="Stylised aerial survey map">
      <svg viewBox="0 0 640 480" role="img" aria-label="Survey grid and contour lines">
        <defs>
          <linearGradient id="mapGround" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#dceaf7" />
            <stop offset="1" stopColor="#edf4f1" />
          </linearGradient>
          <pattern id="surveyGrid" width="40" height="40" patternUnits="userSpaceOnUse">
            <path d="M40 0H0V40" fill="none" stroke="#87a8cb" strokeWidth="1" opacity=".55" />
          </pattern>
        </defs>
        <rect width="640" height="480" rx="24" fill="url(#mapGround)" />
        <rect width="640" height="480" rx="24" fill="url(#surveyGrid)" />
        <g fill="none" stroke="#6f9abf" strokeWidth="3" opacity=".8" className="contour-lines">
          <path d="M-20 355C80 290 130 390 220 320S360 245 470 300S580 230 680 280" />
          <path d="M-20 395C70 340 150 430 250 360S390 300 500 350S610 300 680 330" />
          <path d="M70 120C150 70 220 150 300 100S460 40 590 110" />
        </g>
        <g fill="#fff" stroke="#1d5fd1" strokeWidth="3">
          <circle cx="150" cy="225" r="7" /><circle cx="285" cy="180" r="7" />
          <circle cx="410" cy="260" r="7" /><circle cx="520" cy="155" r="7" />
        </g>
        <path d="M150 225L285 180L410 260L520 155" fill="none" stroke="#1d5fd1" strokeWidth="3" strokeDasharray="8 8" className="flight-path" />
      </svg>
    </div>
  );
}

export function LandingPage() {
  return (
    <div className="landing-page">
      <header className="landing-nav">
        <Link className="landing-brand" to="/" aria-label="Drone Mapping and Photogrammetry home">
          <span className="brand-mark"><Map size={20} /></span>
          <span>Drone Mapping and Photogrammetry</span>
        </Link>
        <div className="landing-nav-actions">
          <Link className="btn btn-secondary" to="/signin">Sign In</Link>
          <Link className="btn btn-primary" to="/signup">Get Started</Link>
        </div>
      </header>

      <main>
        <section className="landing-hero">
          <div className="landing-hero-copy">
            <p className="eyebrow">Local-government mapping workspace</p>
            <h1>Drone Mapping and Photogrammetry</h1>
            <p className="landing-subtitle">A Low-Cost Cloud Platform for Local Government</p>
            <div className="landing-hero-actions">
              <Link className="btn btn-primary" to="/signup">Get Started</Link>
              <Link className="btn btn-secondary" to="/signin">Sign In</Link>
            </div>
          </div>
          <MappingVisual />
        </section>

        <section className="landing-section" aria-labelledby="how-heading">
          <p className="eyebrow">Simple workflow</p>
          <h2 id="how-heading">How it works</h2>
          <div className="landing-process-grid">
            <article><UploadCloud /><span>1</span><h3>Upload photos</h3><p>Add overlapping aerial images with content and GPS checks.</p></article>
            <article><Layers3 /><span>2</span><h3>Process</h3><p>Send the dataset to the reconstruction engine as a background job.</p></article>
            <article><Download /><span>3</span><h3>View and download</h3><p>Inspect available maps and 3D results, then export the outputs.</p></article>
          </div>
        </section>

        <section className="landing-section" aria-labelledby="outputs-heading">
          <p className="eyebrow">Project outputs</p>
          <h2 id="outputs-heading">Available where the data supports them</h2>
          <div className="landing-output-grid">
            <article><Map /><h3>Orthomosaic</h3><p>Stitched top-down GeoTIFF map.</p></article>
            <article><Layers3 /><h3>DSM / DTM</h3><p>Surface and terrain elevation models.</p></article>
            <article><Box /><h3>Point cloud</h3><p>3D points for reconstruction inspection.</p></article>
            <article className="planned-output"><h3>Textured mesh</h3><span className="badge badge-warning">Planned</span></article>
          </div>
        </section>
      </main>

      <footer className="landing-footer">
        <span>Final Year Project</span>
        <span>HITEC University Taxila</span>
      </footer>
    </div>
  );
}
