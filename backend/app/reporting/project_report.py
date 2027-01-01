"""PDF project reports built only from persisted project data."""

from __future__ import annotations

import json
from datetime import datetime
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.db.models import Job, Output, Project, UploadedFile, ValidationRun


def _not_available(reason: str) -> str:
    return f"Not available - {reason}"


def _format_datetime(value: datetime | None, reason: str) -> str:
    if value is None:
        return _not_available(reason)
    return value.isoformat()


def _paragraph(value: Any, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(value)).replace("\n", "<br/>"), style)


def _section(title: str, heading_style: ParagraphStyle, story: list) -> None:
    story.extend((Spacer(1, 0.12 * inch), Paragraph(escape(title), heading_style)))


def _table(rows: list[list[Any]], styles: dict[str, ParagraphStyle]) -> Table:
    table = Table(
        [
            [_paragraph(cell, styles["label"]), _paragraph(value, styles["body"])]
            for cell, value in rows
        ],
        colWidths=(1.65 * inch, 5.55 * inch),
        repeatRows=0,
        hAlign="LEFT",
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef3f8")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d4dce6")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def build_project_report(
    project: Project,
    files: list[UploadedFile],
    validation: ValidationRun | None,
    jobs: list[Job],
    outputs: list[Output],
    stored_output_ids: set[str],
) -> bytes:
    """Render a report using database records and verified storage-file presence."""
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title="P169 Project Report",
        pageCompression=0,
    )
    base = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle(
            "ReportTitle",
            parent=base["Title"],
            alignment=TA_CENTER,
            textColor=colors.HexColor("#17375e"),
            spaceAfter=12,
        ),
        "heading": ParagraphStyle(
            "ReportHeading",
            parent=base["Heading2"],
            textColor=colors.HexColor("#17375e"),
            spaceBefore=8,
            spaceAfter=6,
        ),
        "label": ParagraphStyle("ReportLabel", parent=base["BodyText"], fontName="Helvetica-Bold"),
        "body": ParagraphStyle(
            "ReportBody",
            parent=base["BodyText"],
            wordWrap="CJK",
            splitLongWords=True,
        ),
        "small": ParagraphStyle("ReportSmall", parent=base["BodyText"], fontSize=8, leading=10),
    }

    story = [
        Paragraph("Project Report", styles["title"]),
        Paragraph("Accuracy was not evaluated.", styles["body"]),
    ]

    _section("Project details", styles["heading"], story)
    story.append(
        _table(
            [
                ("Project name", project.name or _not_available("no project name is stored.")),
                ("Project ID", project.id),
                (
                    "Location",
                    project.location_label or _not_available("no location is stored."),
                ),
                ("Project status", project.status or _not_available("no status is stored.")),
                (
                    "Requested CRS",
                    project.requested_crs or _not_available("no requested CRS is stored."),
                ),
                (
                    "Resolved CRS",
                    project.resolved_crs or _not_available("no resolved CRS is stored."),
                ),
                ("Scale known", "Yes" if project.scale_known else "No"),
                (
                    "Footprint",
                    json.dumps(project.footprint_geojson, sort_keys=True)
                    if project.footprint_geojson
                    else _not_available("no project footprint is stored."),
                ),
                ("Created", _format_datetime(project.created_at, "project creation time is missing.")),
                ("Last updated", _format_datetime(project.updated_at, "project update time is missing.")),
            ],
            styles,
        )
    )

    _section("Dataset summary", styles["heading"], story)
    if files:
        total_bytes = sum(file.size_bytes for file in files)
        valid_count = sum(file.is_valid and not file.is_duplicate for file in files)
        gps_count = sum(file.gps_lat is not None and file.gps_lon is not None for file in files)
        dimensions = [
            (file.width_px, file.height_px)
            for file in files
            if file.width_px is not None and file.height_px is not None
        ]
        cameras = sorted({file.camera_make_model for file in files if file.camera_make_model})
        mime_counts: dict[str, int] = {}
        for file in files:
            mime_counts[file.mime_detected] = mime_counts.get(file.mime_detected, 0) + 1
        resolution = (
            f"width {min(width for width, _ in dimensions)}-{max(width for width, _ in dimensions)} px; "
            f"height {min(height for _, height in dimensions)}-{max(height for _, height in dimensions)} px"
            if dimensions
            else _not_available("image dimensions were not stored.")
        )
        file_rows = [
            ("Uploaded image records", str(len(files))),
            ("Valid, non-duplicate images", str(valid_count)),
            (
                "Invalid, non-duplicate images",
                str(sum(not file.is_valid and not file.is_duplicate for file in files)),
            ),
            ("Duplicate images", str(sum(file.is_duplicate for file in files))),
            ("Total stored image bytes", str(total_bytes)),
            (
                "Detected file types",
                ", ".join(f"{mime}: {count}" for mime, count in sorted(mime_counts.items()))
                if mime_counts
                else _not_available("detected file types were not stored."),
            ),
            ("Images with GPS coordinates", f"{gps_count} of {len(files)}"),
            ("Stored resolution range", resolution),
            (
                "Camera make/model",
                ", ".join(cameras) if cameras else _not_available("camera data was not stored."),
            ),
            (
                "Dataset source/licence",
                _not_available("dataset source and licence are not stored in project records."),
            ),
        ]
    else:
        file_rows = [
            (
                "Uploaded image records",
                _not_available("no uploaded image records are stored for this project."),
            ),
            (
                "Dataset source/licence",
                _not_available("dataset source and licence are not stored in project records."),
            ),
        ]
    file_rows.append(
        (
            "Latest validation",
            (
                f"{'Can process' if validation.can_process else 'Cannot process'}; "
                f"{validation.valid_images} valid of {validation.total_files}; "
                f"{validation.corrupt_count} corrupt; {validation.duplicate_count} duplicates; "
                f"{validation.gps_present_count} with GPS; "
                f"detected CRS {validation.detected_epsg or _not_available('validation did not detect a CRS.')}; "
                f"recorded {validation.created_at.isoformat()}"
            )
            if validation
            else _not_available("no validation run is stored for this project."),
        )
    )
    story.append(_table(file_rows, styles))
    if files:
        image_rows = [
            [
                _paragraph("Image", styles["label"]),
                _paragraph("Detected type", styles["label"]),
                _paragraph("Size (bytes)", styles["label"]),
                _paragraph("Resolution", styles["label"]),
                _paragraph("GPS", styles["label"]),
                _paragraph("Validation / note", styles["label"]),
            ]
        ]
        for file in files:
            if file.validation_error:
                file_result = file.validation_error
            elif file.is_duplicate:
                file_result = "Duplicate"
            elif file.is_valid:
                file_result = "Valid"
            else:
                file_result = _not_available("per-file validation is not stored.")
            image_rows.append(
                [
                    _paragraph(file.original_name, styles["small"]),
                    _paragraph(file.mime_detected, styles["small"]),
                    _paragraph(str(file.size_bytes), styles["small"]),
                    _paragraph(
                        f"{file.width_px}x{file.height_px}"
                        if file.width_px is not None and file.height_px is not None
                        else _not_available("image dimensions were not stored."),
                        styles["small"],
                    ),
                    _paragraph(
                        f"{file.gps_lat}, {file.gps_lon}"
                        if file.gps_lat is not None and file.gps_lon is not None
                        else _not_available("GPS coordinates were not stored for this image."),
                        styles["small"],
                    ),
                    _paragraph(file_result, styles["small"]),
                ]
            )
        image_table = Table(
            image_rows,
            colWidths=(1.35 * inch, 0.9 * inch, 0.75 * inch, 0.8 * inch, 0.95 * inch, 1.95 * inch),
            repeatRows=1,
        )
        image_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef3f8")),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d4dce6")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(image_table)

    _section("Validation details", styles["heading"], story)
    if validation and validation.issues_summary:
        for issue in validation.issues_summary:
            severity = issue.get("severity") or _not_available("issue severity is not stored.")
            code = issue.get("code") or _not_available("issue code is not stored.")
            filename = issue.get("filename") or _not_available("issue is not tied to a file.")
            message = issue.get("message") or _not_available("issue message is not stored.")
            story.append(
                _paragraph(
                    f"{severity} / {code} / {filename}: {message}",
                    styles["small"],
                )
            )
    elif validation:
        story.append(_paragraph("No issues recorded in the stored validation run.", styles["body"]))
    else:
        story.append(
            _paragraph(
                _not_available("no validation run is stored for this project."),
                styles["body"],
            )
        )

    _section("Processing jobs and settings", styles["heading"], story)
    if not jobs:
        story.append(
            _paragraph(
                _not_available("no processing jobs are stored for this project."),
                styles["body"],
            )
        )
    for job in jobs:
        requested = (
            ", ".join(job.requested_outputs)
            if job.requested_outputs
            else _not_available("no requested outputs are stored for this job.")
        )
        options = (
            json.dumps(job.engine_options, sort_keys=True)
            if job.engine_options
            else _not_available("no engine options are stored for this job.")
        )
        job_rows = [
            ("Job ID", job.id),
            ("Engine", job.engine_name or _not_available("no engine name is stored.")),
            ("Status", job.state or _not_available("no job status is stored.")),
            ("Attempt", str(job.attempt_number)),
            ("Progress", f"{job.progress_pct}%"),
            ("Requested outputs", requested),
            ("Engine settings", options),
            ("Input image count", str(job.input_image_count)),
            (
                "Registered image count",
                str(job.registered_image_count)
                if job.registered_image_count is not None
                else _not_available("the engine did not record a registered-image count."),
            ),
            ("Created", _format_datetime(job.created_at, "job creation time is missing.")),
            (
                "Started",
                _format_datetime(job.started_at, "the job has no stored start time."),
            ),
            ("Ended", _format_datetime(job.ended_at, "the job has no stored end time.")),
            (
                "Worker peak RAM (not container peak)",
                f"{job.peak_ram_mb} MB"
                if job.peak_ram_mb is not None
                else _not_available("no peak-memory value is stored."),
            ),
            (
                "Disk used",
                f"{job.disk_used_mb} MB"
                if job.disk_used_mb is not None
                else _not_available("no disk-use value is stored."),
            ),
        ]
        story.append(_table(job_rows, styles))
        job_errors = [job.error_message] if job.error_message else []
        job_errors.extend(
            f"{log.level} ({log.created_at.isoformat()}): {log.message}"
            for log in job.logs
            if log.level.lower() in {"error", "warn", "warning"}
        )
        story.append(
            _paragraph(
                "Errors and warnings: "
                + ("; ".join(job_errors) if job_errors else "None recorded in stored job data."),
                styles["small"],
            )
        )
        story.append(Spacer(1, 0.08 * inch))

    _section("Available outputs", styles["heading"], story)
    output_rows = [
        [
            _paragraph("Output", styles["label"]),
            _paragraph("Format / CRS", styles["label"]),
            _paragraph("Availability / reason", styles["label"]),
            _paragraph("Size", styles["label"]),
        ]
    ]
    recorded_outputs = {(output.job_id, output.output_type) for output in outputs}
    for job in jobs:
        for output_type in job.requested_outputs:
            if (job.id, output_type) not in recorded_outputs:
                output_rows.append(
                    [
                        _paragraph(output_type, styles["body"]),
                        _paragraph(_not_available("no output format or CRS was recorded."), styles["body"]),
                        _paragraph(
                            _not_available("the job has no stored output record for this request."),
                            styles["body"],
                        ),
                        _paragraph(_not_available("no output size was recorded."), styles["body"]),
                    ]
                )
    if outputs:
        for output in outputs:
            if not output.available:
                availability = output.unavailable_reason or _not_available(
                    "the stored output record marks it unavailable."
                )
            elif not output.storage_key:
                availability = _not_available("the output storage key is not recorded.")
            elif output.id not in stored_output_ids:
                availability = _not_available("the output file is missing from storage.")
            else:
                availability = "Available; file exists in storage."
            output_rows.append(
                [
                    _paragraph(output.output_type, styles["body"]),
                    _paragraph(
                        f"{output.format}; {output.crs or _not_available('no CRS is stored.')}",
                        styles["body"],
                    ),
                    _paragraph(availability, styles["body"]),
                    _paragraph(
                        str(output.size_bytes)
                        if output.size_bytes is not None
                        else _not_available("output size is not stored."),
                        styles["body"],
                    ),
                ]
            )
    if len(output_rows) > 1:
        output_table = Table(
            output_rows,
            colWidths=(1.15 * inch, 1.35 * inch, 3.75 * inch, 0.95 * inch),
            repeatRows=1,
        )
        output_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef3f8")),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d4dce6")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(output_table)
    else:
        story.append(
            _paragraph(
                _not_available("no output records are stored for this project."),
                styles["body"],
            )
        )

    _section("Limitations", styles["heading"], story)
    story.extend(
        [
            _paragraph("Accuracy was not evaluated.", styles["body"]),
            _paragraph(
                "This report reflects only project, dataset, validation, job, log, and output "
                "records stored by the application when the report was requested. Missing "
                "records or files are identified as not available with the recorded reason.",
                styles["body"],
            ),
            _paragraph(
                "The stored peak-RAM value measures worker-process RSS; it is not the "
                "NodeODM container peak-RAM measurement.",
                styles["body"],
            ),
        ]
    )

    def draw_page_number(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#566579"))
        canvas.drawString(0.65 * inch, 0.38 * inch, "P169 Project Report")
        canvas.drawRightString(7.85 * inch, 0.38 * inch, f"Page {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=draw_page_number, onLaterPages=draw_page_number)
    return buffer.getvalue()
