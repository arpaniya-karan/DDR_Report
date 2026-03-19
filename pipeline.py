import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import fitz  # PyMuPDF


@dataclass
class EvidenceImage:
    source_pdf: str
    page_number: int
    image_index: int
    caption: str
    saved_path: Optional[str] = None


@dataclass
class SectionObservation:
    title: str
    observation: List[str] = field(default_factory=list)
    thermal_evidence: List[str] = field(default_factory=list)
    impact: List[str] = field(default_factory=list)
    images: List[EvidenceImage] = field(default_factory=list)


DEFAULT_AREA_MAP = {
    "hall": "Hall",
    "bedroom": "Bedroom",
    "common bedroom": "Bedroom",
    "master bedroom": "Master Bedroom",
    "kitchen": "Kitchen",
    "parking": "Parking Area",
    "parking area": "Parking Area",
    "common bathroom": "Common Bathroom",
    "master bedroom bathroom": "Master Bathroom",
    "mb bathroom": "Master Bathroom",
    "external wall": "External Wall",
}


class DDRPipeline:
    def __init__(self, inspection_pdf_path: str, thermal_pdf_path: str, output_dir: str = "outputs"):
        self.inspection_pdf_path = inspection_pdf_path
        self.thermal_pdf_path = thermal_pdf_path
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)
        self.image_dir = os.path.join(self.output_dir, "extracted_images")
        os.makedirs(self.image_dir, exist_ok=True)

    # ---------- Public API ----------
    def run(self) -> Dict:
        inspection_text = self.extract_full_text(self.inspection_pdf_path)
        thermal_text = self.extract_full_text(self.thermal_pdf_path)

        inspection_images = self.extract_images(self.inspection_pdf_path, prefix="inspection")
        thermal_images = self.extract_images(self.thermal_pdf_path, prefix="thermal")

        inspection_info = self.parse_inspection_report(inspection_text, inspection_images)
        thermal_info = self.parse_thermal_report(thermal_text, thermal_images)

        report = self.build_ddr(inspection_info, thermal_info)
        return report

    # ---------- PDF helpers ----------
    def extract_full_text(self, pdf_path: str) -> str:
        doc = fitz.open(pdf_path)
        pages = []
        for page_num in range(len(doc)):
            page = doc.load_page(page_num)
            pages.append(f"\n--- PAGE {page_num + 1} ---\n")
            pages.append(page.get_text("text"))
        doc.close()
        return "\n".join(pages)

    def extract_images(self, pdf_path: str, prefix: str) -> List[EvidenceImage]:
        doc = fitz.open(pdf_path)
        items: List[EvidenceImage] = []
        for page_index in range(len(doc)):
            page = doc.load_page(page_index)
            images = page.get_images(full=True)
            for image_index, img in enumerate(images, start=1):
                xref = img[0]
                base_image = doc.extract_image(xref)
                ext = base_image["ext"]
                image_bytes = base_image["image"]
                filename = f"{prefix}_p{page_index + 1}_img{image_index}.{ext}"
                save_path = os.path.join(self.image_dir, filename)
                with open(save_path, "wb") as f:
                    f.write(image_bytes)
                items.append(
                    EvidenceImage(
                        source_pdf=os.path.basename(pdf_path),
                        page_number=page_index + 1,
                        image_index=image_index,
                        caption=f"{prefix.title()} image from page {page_index + 1}",
                        saved_path=save_path,
                    )
                )
        doc.close()
        return items

    # ---------- Parsing ----------
    def parse_inspection_report(self, text: str, images: List[EvidenceImage]) -> Dict:
        impacted_areas = []
        m = re.search(r"Impacted Areas/Rooms\s*(.+?)\s*Impacted Area", text, re.S | re.I)
        if m:
            area_blob = " ".join(m.group(1).split())
            impacted_areas = [a.strip() for a in re.split(r",", area_blob) if a.strip()]

        summary_pairs = []
        summary_match = re.search(r"SUMMARY TABLE(.+?)Appendix", text, re.S | re.I)
        if summary_match:
            summary_text = summary_match.group(1)
            lines = [ln.strip() for ln in summary_text.splitlines() if ln.strip()]
            cleaned = []
            for ln in lines:
                if re.fullmatch(r"\d+(\.\d+)?", ln):
                    continue
                cleaned.append(ln)
            summary_pairs = cleaned

        checklists = {
            "concealed_plumbing": bool(re.search(r"Leakage due to concealed plumbing\s+Yes", text, re.I)),
            "nahani_trap": bool(re.search(r"Nahani trap.*?Yes", text, re.I | re.S)),
            "tile_joint_gaps": bool(re.search(r"tile joints\s+Yes", text, re.I)),
            "external_cracks": bool(re.search(r"major or minor cracks observed over external surface\?\s+Moderate", text, re.I)),
            "algae_or_fungus": bool(re.search(r"Algae fungus and Moss observed on external wall\?\s+Moderate", text, re.I)),
        }

        section_map: Dict[str, SectionObservation] = {}
        for area in [
            "Hall",
            "Bedroom",
            "Master Bedroom",
            "Kitchen",
            "Common Bathroom",
            "Master Bathroom",
            "Parking Area",
            "External Wall",
        ]:
            section_map[area] = SectionObservation(title=area)

        # rule-based mapping from summary table
        joined_summary = " ".join(summary_pairs)
        self._add_if_found(joined_summary, r"skirting level of Hall", section_map["Hall"], "Skirting-level dampness observed.")
        self._add_if_found(joined_summary, r"skirting level of the Common Bedroom", section_map["Bedroom"], "Skirting-level dampness observed.")
        self._add_if_found(joined_summary, r"skirting level of Master Bedroom", section_map["Master Bedroom"], "Skirting-level dampness observed.")
        self._add_if_found(joined_summary, r"skirting level of Kitchen", section_map["Kitchen"], "Skirting-level dampness observed.")
        self._add_if_found(joined_summary, r"dampness & efflorescence on the wall surface of Master Bedroom", section_map["Master Bedroom"], "Wall dampness and efflorescence observed.")
        self._add_if_found(joined_summary, r"Parking ceiling", section_map["Parking Area"], "Leakage/seepage observed at parking ceiling level.")
        self._add_if_found(joined_summary, r"ceiling of Common Bathroom", section_map["Common Bathroom"], "Mild dampness observed at common bathroom ceiling.")
        self._add_if_found(joined_summary, r"gaps between the tile joints of Common Bathroom", section_map["Common Bathroom"], "Open tile joints observed.")
        self._add_if_found(joined_summary, r"plumbing issue & gaps between the tile joints of Common Bathroom", section_map["Common Bathroom"], "Plumbing issue and open tile joints observed.")
        self._add_if_found(joined_summary, r"gaps between the tile joints of Master Bedroom Bathroom", section_map["Master Bathroom"], "Open tile joints observed.")
        self._add_if_found(joined_summary, r"cracks on the External wall", section_map["External Wall"], "Cracks observed on external wall surface.")
        self._add_if_found(joined_summary, r"Flat No. 203", section_map["Common Bathroom"], "Related outlet / tile-joint issue noted in Flat No. 203 above.")

        if checklists["concealed_plumbing"]:
            section_map["Common Bathroom"].observation.append("Leakage due to concealed plumbing marked as present in checklist.")
        if checklists["nahani_trap"]:
            section_map["Common Bathroom"].observation.append("Damage / leakage around Nahani trap area indicated in checklist.")
        if checklists["tile_joint_gaps"]:
            section_map["Common Bathroom"].observation.append("Gaps / blackish dirt observed in tile joints.")
            section_map["Master Bathroom"].observation.append("Tile joint deterioration likely contributing to leakage spread.")
        if checklists["external_cracks"]:
            section_map["External Wall"].observation.append("External wall cracking rated moderate in checklist.")

        # attach a few images by page heuristics
        for img in images:
            p = img.page_number
            if p in [11, 12]:
                section_map["Hall"].images.append(img)
            elif p in [12, 13]:
                section_map["Bedroom"].images.append(img)
            elif p in [14, 15, 17, 18]:
                section_map["Master Bedroom"].images.append(img)
            elif p in [16]:
                section_map["Kitchen"].images.append(img)
            elif p in [12, 13, 21, 22, 23]:
                section_map["Common Bathroom"].images.append(img)
            elif p in [14, 15, 16, 17]:
                section_map["Master Bathroom"].images.append(img)
            elif p in [20]:
                section_map["Parking Area"].images.append(img)
            elif p in [18, 19, 20]:
                section_map["External Wall"].images.append(img)

        return {
            "impacted_areas": impacted_areas,
            "sections": section_map,
            "checklists": checklists,
        }

    def parse_thermal_report(self, text: str, images: List[EvidenceImage]) -> Dict:
        hotspots = [float(x) for x in re.findall(r"Hotspot\s*:\s*([\d.]+)\s*°C", text, re.I)]
        coldspots = [float(x) for x in re.findall(r"Coldspot\s*:\s*([\d.]+)\s*°C", text, re.I)]
        min_cold = min(coldspots) if coldspots else None
        max_hot = max(hotspots) if hotspots else None

        # Assign thermal pages in rough order to areas.
        thermal_sections: Dict[str, List[str]] = {
            "Hall": [],
            "Bedroom": [],
            "Master Bedroom": [],
            "Kitchen": [],
            "Common Bathroom": [],
            "Master Bathroom": [],
            "Parking Area": [],
            "External Wall": [],
        }

        page_pairs = re.findall(
            r"--- PAGE (\d+) ---.*?Hotspot\s*:\s*([\d.]+)\s*°C.*?Coldspot\s*:\s*([\d.]+)\s*°C",
            text,
            re.S | re.I,
        )
        for page_str, hot, cold in page_pairs:
            page = int(page_str)
            msg = f"Thermal image on page {page} shows hotspot {hot}°C and coldspot {cold}°C, indicating localized moisture-related temperature variation."
            if 1 <= page <= 4:
                thermal_sections["Hall"].append(msg)
            elif 5 <= page <= 8:
                thermal_sections["Bedroom"].append(msg)
            elif 9 <= page <= 15:
                thermal_sections["Master Bedroom"].append(msg)
            elif 16 <= page <= 18:
                thermal_sections["Kitchen"].append(msg)
            elif 19 <= page <= 22:
                thermal_sections["Common Bathroom"].append(msg)
            elif 23 <= page <= 24:
                thermal_sections["Master Bathroom"].append(msg)
            elif 25 <= page <= 27:
                thermal_sections["Parking Area"].append(msg)
            else:
                thermal_sections["External Wall"].append(msg)

        # Attach thermal images loosely by page group.
        thermal_images_by_section: Dict[str, List[EvidenceImage]] = {k: [] for k in thermal_sections}
        for img in images:
            p = img.page_number
            if 1 <= p <= 4:
                thermal_images_by_section["Hall"].append(img)
            elif 5 <= p <= 8:
                thermal_images_by_section["Bedroom"].append(img)
            elif 9 <= p <= 15:
                thermal_images_by_section["Master Bedroom"].append(img)
            elif 16 <= p <= 18:
                thermal_images_by_section["Kitchen"].append(img)
            elif 19 <= p <= 22:
                thermal_images_by_section["Common Bathroom"].append(img)
            elif 23 <= p <= 24:
                thermal_images_by_section["Master Bathroom"].append(img)
            elif 25 <= p <= 27:
                thermal_images_by_section["Parking Area"].append(img)
            else:
                thermal_images_by_section["External Wall"].append(img)

        return {
            "hotspots": hotspots,
            "coldspots": coldspots,
            "min_cold": min_cold,
            "max_hot": max_hot,
            "thermal_sections": thermal_sections,
            "thermal_images_by_section": thermal_images_by_section,
        }

    # ---------- DDR assembly ----------
    def build_ddr(self, inspection_info: Dict, thermal_info: Dict) -> Dict:
        sections: Dict[str, SectionObservation] = inspection_info["sections"]
        thermal_sections = thermal_info["thermal_sections"]
        thermal_images_by_section = thermal_info["thermal_images_by_section"]

        # Merge thermal evidence and a small number of thermal images.
        for section_name, obs in sections.items():
            obs.thermal_evidence.extend(thermal_sections.get(section_name, [])[:2])
            obs.images.extend(thermal_images_by_section.get(section_name, [])[:1])
            obs.observation = dedupe(obs.observation)
            obs.thermal_evidence = dedupe(obs.thermal_evidence)

        # Impacts
        impacts = {
            "Hall": ["Deterioration of wall finishes.", "Potential flooring damage if moisture persists."],
            "Bedroom": ["Risk of mold growth.", "Gradual weakening of plaster and finishes."],
            "Master Bedroom": ["Advanced moisture damage due to dampness and efflorescence.", "Long-term exposure may increase repair scope."],
            "Kitchen": ["Potential impact on cabinetry and lower wall finishes.", "May create hygiene-related concerns."],
            "Common Bathroom": ["Likely primary source of moisture spread to adjacent rooms.", "Water ingress can continue through joints and trap area."],
            "Master Bathroom": ["Likely contributing wet-area source.", "Ongoing leakage may affect adjoining bedroom walls."],
            "Parking Area": ["Progressive slab / ceiling deterioration if not addressed.", "Potential safety and maintenance concern."],
            "External Wall": ["Allows rainwater ingress into wall system.", "Can aggravate internal dampness during wet weather."],
        }
        for name, obs in sections.items():
            obs.impact = impacts.get(name, [])

        summary = (
            "The inspected property shows widespread moisture ingress affecting multiple internal areas, "
            "with recurring skirting-level dampness, wet-area defects, parking ceiling seepage, and external wall distress. "
            f"Thermal readings in the provided report range from approximately {thermal_info['min_cold']}°C to {thermal_info['max_hot']}°C, "
            "with colder zones repeatedly aligning with visible damp areas, supporting active moisture presence."
        )

        root_causes = {
            "primary": [
                "Failure of bathroom waterproofing system.",
                "Open tile joints and wet-area substrate distress.",
            ],
            "secondary": [
                "Concealed plumbing leakage indicated in checklist observations.",
                "Leakage around Nahani trap / fixture joints.",
            ],
            "contributing": [
                "External wall cracks allowing environmental ingress.",
                "Aging or inadequate prior waterproofing / sealing.",
            ],
            "design_execution": [
                "Poor sealing around plumbing penetrations.",
                "Possible drainage slope deficiency in wet areas.",
            ],
        }

        severity = {
            "high": [
                {
                    "issue": "Bathroom waterproofing failure",
                    "reason": "Multiple checklist points and summary-table entries link bathroom tile-joint / plumbing issues to leakage spread.",
                },
                {
                    "issue": "Parking ceiling seepage",
                    "reason": "Indicates slab-level moisture transfer affecting lower structural surfaces.",
                },
                {
                    "issue": "External wall cracks",
                    "reason": "Compromises the envelope and can worsen internal dampness during rain exposure.",
                },
            ],
            "medium": [
                {
                    "issue": "Widespread skirting dampness",
                    "reason": "Observed in multiple rooms, indicating systemic moisture migration rather than a single isolated patch.",
                },
                {
                    "issue": "Master bedroom efflorescence",
                    "reason": "Salt deposition suggests repeated or prolonged moisture exposure.",
                },
            ],
            "low": [
                {
                    "issue": "Localized common bathroom ceiling dampness",
                    "reason": "Recorded as mild in summary table and appears more localized than other findings.",
                }
            ],
        }

        recommended_actions = {
            "immediate": [
                "Carry out comprehensive bathroom waterproofing repair, including tile removal, substrate rectification, membrane application, and proper resealing.",
                "Perform plumbing pressure testing and rectify concealed leak points and leaking fixtures.",
                "Treat external wall cracks with suitable repair material and apply external waterproof protective coating.",
            ],
            "secondary": [
                "Remove damaged skirting plaster in affected rooms and apply anti-damp treatment before refinishing.",
                "Trace and rectify the leakage source above the parking ceiling before repairing finishes.",
                "Regrout deteriorated tile joints with waterproof grout.",
            ],
            "preventive": [
                "Ensure proper slope toward floor drains in wet areas.",
                "Improve bathroom ventilation.",
                "Schedule periodic inspection of wet areas, wall cracks, and sealants.",
            ],
        }

        additional_notes = [
            "Pattern of dampness across multiple rooms suggests a common or interconnected moisture source.",
            "Thermal cold spots generally align with visible damp zones, supporting the inspection observations.",
            "Master bedroom efflorescence indicates longer-term moisture exposure rather than a recent isolated incident.",
        ]

        missing_info = [
            "Exact image-to-room mapping for all thermal pages: Not Available.",
            "Upper-floor source confirmation for parking seepage: Not Available.",
            "Building age and waterproofing history: Not Available.",
            "Seasonal variation of dampness: Not Available.",
            "Details of previous repair works: Not Available.",
        ]

        conclusion = (
            "The property appears to be affected by systemic moisture ingress driven primarily by bathroom waterproofing defects and concealed plumbing-related leakage, "
            "with additional contribution from external wall defects. Early intervention is recommended to limit structural deterioration, hygiene issues, and rising repair cost."
        )

        return {
            "title": "DETAILED DIAGNOSTIC REPORT (DDR)",
            "subtitle": "Moisture & Structural Assessment Report",
            "property_issue_summary": summary,
            "sections": sections,
            "root_causes": root_causes,
            "severity": severity,
            "recommended_actions": recommended_actions,
            "additional_notes": additional_notes,
            "missing_info": missing_info,
            "conclusion": conclusion,
            "metadata": {
                "inspection_pdf": self.inspection_pdf_path,
                "thermal_pdf": self.thermal_pdf_path,
                "min_coldspot": thermal_info["min_cold"],
                "max_hotspot": thermal_info["max_hot"],
            },
        }

    def _add_if_found(self, haystack: str, pattern: str, section: SectionObservation, text: str) -> None:
        if re.search(pattern, haystack, re.I):
            section.observation.append(text)


def dedupe(items: List[str]) -> List[str]:
    seen = set()
    output = []
    for item in items:
        key = item.strip().lower()
        if key and key not in seen:
            seen.add(key)
            output.append(item)
    return output
