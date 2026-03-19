import json
import os
import tempfile
from pathlib import Path

import streamlit as st

from pdf_generator import DDRPDFGenerator
from pipeline import DDRPipeline


st.set_page_config(page_title="DDR Report Generator", page_icon="📄", layout="wide")

st.title("📄 DDR Report Generator")
st.caption("AI-generated structured report based on inspection and thermal data")

st.write(
    "Upload the inspection report PDF and thermal report PDF. "
    "This system extracts observations, correlates thermal evidence, and generates a structured client-ready DDR."
)

# Sidebar
with st.sidebar:
    st.markdown("## ⚙️ How it works")
    st.caption("End-to-end pipeline overview")
    st.markdown(
        """
### 1. Extract inspection and thermal data
- Read both PDFs
- Extract text and supporting images

### 2. Process raw findings
- Clean extracted content
- Organize observations by area/issue

### 3. Correlate evidence
- Match visible inspection defects with thermal anomalies
- Link repeated patterns across rooms and wet areas

### 4. Generate structured DDR
- Build a structured JSON representation
- Preserve missing data as explicit gaps where needed

### 5. Create final client report
- Convert structured findings into a clean PDF
- Include supporting images in relevant sections
        """
    )

inspection_file = st.file_uploader("Upload Inspection Report PDF", type=["pdf"], key="inspection")
thermal_file = st.file_uploader("Upload Thermal Report PDF", type=["pdf"], key="thermal")

if inspection_file and thermal_file:
    if st.button("Generate Final DDR Report", type="primary", use_container_width=False):
        with st.spinner("Processing PDFs and generating report..."):
            temp_dir = tempfile.mkdtemp(prefix="ddr_app_")
            inspection_path = os.path.join(temp_dir, inspection_file.name)
            thermal_path = os.path.join(temp_dir, thermal_file.name)

            with open(inspection_path, "wb") as f:
                f.write(inspection_file.read())

            with open(thermal_path, "wb") as f:
                f.write(thermal_file.read())

            output_dir = os.path.join(temp_dir, "output")
            os.makedirs(output_dir, exist_ok=True)

            pipeline = DDRPipeline(
                inspection_pdf_path=inspection_path,
                thermal_pdf_path=thermal_path,
                output_dir=output_dir,
            )
            ddr = pipeline.run()

            json_path = os.path.join(output_dir, "ddr_output.json")
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(ddr, f, indent=2, ensure_ascii=False, default=str)

            pdf_path = os.path.join(output_dir, "DDR_Report.pdf")
            generator = DDRPDFGenerator(pdf_path)
            generator.build(ddr)

        st.success("DDR generated successfully.")

        st.divider()

        col1, col2 = st.columns([1.5, 1])

        with col1:
            with st.container(border=True):
                st.subheader("Quick Summary")
                st.write(ddr.get("property_issue_summary", "Not Available"))
                st.markdown("---")
                st.markdown(f"### Conclusion\n{ddr.get('conclusion', 'Not Available')}")

        with col2:
            with st.container(border=True):
                st.subheader("Downloads")
                st.write("Download the final client-ready report.")
                with open(pdf_path, "rb") as f:
                    st.download_button(
                        "Download Final DDR Report (PDF)",
                        data=f,
                        file_name="DDR_Report.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                    )

        st.divider()

        with st.expander("View Raw JSON Output (For Evaluation)"):
            st.json(ddr)

        extracted_dir = Path(output_dir) / "extracted_images"
        image_files = sorted(extracted_dir.glob("*"))[:12]

        if image_files:
            st.subheader("Sample Extracted Images")
            cols = st.columns(3)
            for idx, img_path in enumerate(image_files):
                with cols[idx % 3]:
                    st.image(str(img_path), caption=img_path.name, use_container_width=True)

else:
    st.info("Upload both PDFs to generate the DDR report.")