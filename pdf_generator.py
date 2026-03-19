import os
from typing import Dict, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)


def safe_images(image_paths: List[str], max_count: int = 2) -> List[str]:
    valid = []
    for path in image_paths:
        if path and os.path.exists(path):
            valid.append(path)
        if len(valid) >= max_count:
            break
    return valid


class DDRPDFGenerator:
    def __init__(self, output_pdf_path: str):
        self.output_pdf_path = output_pdf_path
        self.styles = getSampleStyleSheet()

        self.styles["Title"].fontName = "Helvetica-Bold"
        self.styles["Title"].fontSize = 18
        self.styles["Title"].leading = 22
        self.styles["Title"].textColor = colors.HexColor("#111827")

        self.styles["Heading2"].fontName = "Helvetica"
        self.styles["Heading2"].fontSize = 11
        self.styles["Heading2"].leading = 14
        self.styles["Heading2"].textColor = colors.HexColor("#4b5563")

        self.styles.add(
            ParagraphStyle(
                name="SectionTitle",
                fontName="Helvetica-Bold",
                fontSize=13,
                leading=17,
                textColor=colors.HexColor("#1f2937"),
                spaceAfter=8,
                spaceBefore=12,
            )
        )

        self.styles.add(
            ParagraphStyle(
                name="SubSectionTitle",
                fontName="Helvetica-Bold",
                fontSize=11,
                leading=14,
                textColor=colors.HexColor("#111827"),
                spaceAfter=5,
                spaceBefore=8,
            )
        )

        self.styles.add(
            ParagraphStyle(
                name="BodySmall",
                fontName="Helvetica",
                fontSize=9.5,
                leading=13.5,
                textColor=colors.HexColor("#111827"),
                spaceAfter=4,
            )
        )

        self.styles.add(
            ParagraphStyle(
                name="MutedSmall",
                fontName="Helvetica-Oblique",
                fontSize=8.8,
                leading=12,
                textColor=colors.HexColor("#6b7280"),
                spaceAfter=5,
            )
        )

    def build(self, ddr: Dict) -> str:
        doc = SimpleDocTemplate(
            self.output_pdf_path,
            pagesize=A4,
            rightMargin=1.5 * cm,
            leftMargin=1.5 * cm,
            topMargin=1.5 * cm,
            bottomMargin=1.5 * cm,
        )

        story = []

        # Header
        story.append(Paragraph(ddr.get("title", "DETAILED DIAGNOSTIC REPORT (DDR)"), self.styles["Title"]))
        story.append(Paragraph(ddr.get("subtitle", "Moisture & Structural Assessment Report"), self.styles["Heading2"]))
        story.append(Spacer(1, 0.15 * cm))
        story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#9ca3af")))
        story.append(Spacer(1, 0.2 * cm))

        # Summary
        self._add_section(story, "1. Property Issue Summary", [ddr.get("property_issue_summary", "Not Available")])

        # Area-wise observations
        story.append(Paragraph("2. Area-wise Observations", self.styles["SectionTitle"]))

        sections = ddr.get("sections", {})
        for idx, (name, section) in enumerate(sections.items(), start=1):
            block = []

            block.append(Paragraph(f"2.{idx} {name}", self.styles["SubSectionTitle"]))

            observations = getattr(section, "observation", []) or []
            thermal_evidence = getattr(section, "thermal_evidence", []) or []
            impacts = getattr(section, "impact", []) or []
            images = getattr(section, "images", []) or []

            if observations:
                block.append(Paragraph("<b>Observation:</b>", self.styles["BodySmall"]))
                for item in observations:
                    if item and str(item).strip():
                        block.append(Paragraph(f"• {item}", self.styles["BodySmall"]))
            else:
                block.append(Paragraph("• Observation: Not Available", self.styles["BodySmall"]))

            if thermal_evidence:
                block.append(Paragraph("<b>Thermal Evidence:</b>", self.styles["BodySmall"]))
                for item in thermal_evidence:
                    if item and str(item).strip():
                        block.append(Paragraph(f"• {item}", self.styles["BodySmall"]))
            else:
                block.append(Paragraph("• Thermal Evidence: Not Available", self.styles["BodySmall"]))

            if impacts:
                block.append(Paragraph("<b>Impact:</b>", self.styles["BodySmall"]))
                has_impact = False
                for item in impacts:
                    if item and str(item).strip():
                        block.append(Paragraph(f"• {item}", self.styles["BodySmall"]))
                        has_impact = True
                if not has_impact:
                    block.append(Paragraph("• Impact: Not Available", self.styles["BodySmall"]))
            else:
                block.append(Paragraph("• Impact: Not Available", self.styles["BodySmall"]))

            confidence_text = self._infer_confidence(observations, thermal_evidence, images)
            block.append(Paragraph(f"<b>Evidence Strength:</b> {confidence_text}", self.styles["MutedSmall"]))

            image_paths = safe_images([img.saved_path for img in images], max_count=2)
            if image_paths:
                block.append(Paragraph("<b>Supporting Images:</b>", self.styles["BodySmall"]))
                for img_path in image_paths:
                    try:
                        img = Image(img_path)
                        img.drawHeight = 4.8 * cm
                        img.drawWidth = 6.0 * cm
                        block.append(img)
                        block.append(Spacer(1, 0.12 * cm))
                    except Exception:
                        continue
            else:
                block.append(Paragraph("Image Not Available", self.styles["MutedSmall"]))

            block.append(Spacer(1, 0.15 * cm))
            block.append(HRFlowable(width="100%", thickness=0.4, color=colors.HexColor("#d1d5db")))
            block.append(Spacer(1, 0.1 * cm))

            story.append(KeepTogether(block))

        # Root cause
        story.append(PageBreak())
        story.append(Paragraph("3. Probable Root Cause", self.styles["SectionTitle"]))
        root_causes = ddr.get("root_causes", {})
        self._add_labeled_bullets(story, "Primary Cause", root_causes.get("primary", ["Not Available"]))
        self._add_labeled_bullets(story, "Secondary Causes", root_causes.get("secondary", ["Not Available"]))
        self._add_labeled_bullets(story, "Contributing Factors", root_causes.get("contributing", ["Not Available"]))
        self._add_labeled_bullets(
            story,
            "Design / Execution Deficiencies",
            root_causes.get("design_execution", ["Not Available"]),
        )

        # Severity
        story.append(Paragraph("4. Severity Assessment (with Reasoning)", self.styles["SectionTitle"]))
        severity = ddr.get("severity", {})
        for severity_name in ["high", "medium", "low"]:
            story.append(
                Paragraph(f"{severity_name.capitalize()} Severity Issues", self.styles["SubSectionTitle"])
            )
            items = severity.get(severity_name, [])
            if items:
                for item in items:
                    issue = item.get("issue", "Not Available")
                    reason = item.get("reason", "Not Available")
                    story.append(Paragraph(f"• <b>{issue}</b>: {reason}", self.styles["BodySmall"]))
            else:
                story.append(Paragraph("• Not Available", self.styles["BodySmall"]))

        # Recommended actions
        story.append(Paragraph("5. Recommended Actions", self.styles["SectionTitle"]))
        recommended_actions = ddr.get("recommended_actions", {})
        self._add_labeled_bullets(
            story,
            "Immediate Actions",
            recommended_actions.get("immediate", ["Not Available"])
        )
        self._add_labeled_bullets(
            story,
            "Secondary Actions",
            recommended_actions.get("secondary", ["Not Available"])
        )
        self._add_labeled_bullets(
            story,
            "Preventive Measures",
            recommended_actions.get("preventive", ["Not Available"])
        )

        # Additional sections
        self._add_section(story, "6. Additional Notes", ddr.get("additional_notes", ["Not Available"]))
        self._add_section(story, "7. Missing or Unclear Information", ddr.get("missing_info", ["Not Available"]))
        self._add_section(
            story,
            "8. Data Consistency Notes",
            ddr.get("conflicts", ["No major conflicts observed between inspection and thermal data."]),
        )

        story.append(Paragraph("9. Conclusion", self.styles["SectionTitle"]))
        story.append(Paragraph(ddr.get("conclusion", "Not Available"), self.styles["BodySmall"]))

        doc.build(story)
        return self.output_pdf_path

    def _add_section(self, story, title: str, lines: List[str]) -> None:
        story.append(Paragraph(title, self.styles["SectionTitle"]))

        if not lines:
            story.append(Paragraph("• Not Available", self.styles["BodySmall"]))
            return

        valid_found = False
        for line in lines:
            if line and str(line).strip():
                story.append(Paragraph(f"• {line}", self.styles["BodySmall"]))
                valid_found = True
            else:
                story.append(Paragraph("• Not Available", self.styles["BodySmall"]))

        if not valid_found:
            story.append(Paragraph("• Not Available", self.styles["BodySmall"]))

    def _add_labeled_bullets(self, story, label: str, items: List[str]) -> None:
        story.append(Paragraph(label, self.styles["SubSectionTitle"]))

        if not items:
            story.append(Paragraph("• Not Available", self.styles["BodySmall"]))
            return

        valid_found = False
        for item in items:
            if item and str(item).strip():
                story.append(Paragraph(f"• {item}", self.styles["BodySmall"]))
                valid_found = True
            else:
                story.append(Paragraph("• Not Available", self.styles["BodySmall"]))

        if not valid_found:
            story.append(Paragraph("• Not Available", self.styles["BodySmall"]))

    def _infer_confidence(self, observations: List[str], thermal_evidence: List[str], images: List) -> str:
        has_obs = bool(observations)
        has_thermal = bool(thermal_evidence)
        has_images = bool(images)

        if has_obs and has_thermal and has_images:
            return "High — supported by visual observation, thermal evidence, and extracted images."
        if has_obs and has_thermal:
            return "Medium-High — supported by both inspection observations and thermal evidence."
        if has_obs or has_thermal:
            return "Medium — supported by partial evidence."
        return "Low — limited evidence available."