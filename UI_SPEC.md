## 5. User Screens

Clean dashboard layout with a **dark blue sidebar**, plain-English copy, sensible defaults, collapsed advanced settings, and **one primary action button** ("Start Processing"). Every screen includes **loading**, **empty**, and **error** states in plain English.

1. **Projects List**
   - Cards/table: project name, location, image count, latest job state badge, date, quick open button.
   - Empty state explains how to start a first mapping project.
2. **New Project**
   - Form: Project Name, Location label, CRS (default: `Auto from photo GPS`).
   - Drag-and-drop chunked uploader for JPG/TIFF with live upload progress, pause/retry on failed chunks, and per-file validation pills (valid, corrupt, duplicate, missing GPS, low resolution) with plain-English explanations and a remove/re-upload action.
   - Output checkboxes (`Orthomosaic`, `DSM`, `DTM`, `Point Cloud`, `Textured Mesh`).
   - Collapsed **Advanced Settings** section (verified NodeODM presets/options only).
   - Single **"Start Processing"** button (disabled with plain-English reason if dataset has blocking errors).
3. **Processing Status**
   - Clear stage/progress bar (`Queued → Uploading to Engine → Running → Post-processing Outputs → Complete`), elapsed time, registered images (once reported), live log viewer (expandable), **Cancel** and **Retry** buttons.
   - Honest state messages when a worker or engine restarts ("Reconnecting to processing job...").
4. **Results**
   - **2D Map (Leaflet):** Layer toggles (Orthomosaic, DSM, DTM, Contours), opacity slider, elevation colour legend, scale bar.
   - **Measurement Tools:** Distance and area drawing (disabled with explanation if scale is unknown). Always displays the projected CRS used.
   - **Contour Panel:** Choose source surface (`DTM` recommended, or `DSM` clearly labelled as including buildings/trees), interval in metres, Generate & Export (GeoJSON / Shapefile zip).
   - **3D Point Cloud Viewer:** Interactive orbit/zoom/pan view of the reconstructed point cloud.
   - Notice banner for any output that could not be produced (e.g., no GPS → georeferenced orthomosaic unavailable, with reason).
5. **Downloads & Report**
   - Table of every output (GeoTIFF/COG, LAZ/LAS, Mesh, Contours GeoJSON/Shapefile, PDF Report) with file size, CRS, and download button.
   - One-click **Generate PDF Report** containing project details, dataset summary, settings, processing time, measured resource use, map images, outputs list, measurements, and limitations.
