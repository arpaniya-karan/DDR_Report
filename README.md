# DDR Report Generator (No API Key Needed)

This is a rule-based AI-style workflow for generating a DDR (Detailed Diagnostic Report) from:
- Inspection Report PDF
- Thermal Report PDF

## Files
- `app.py` → Streamlit UI
- `pipeline.py` → extraction + parsing + DDR building logic
- `pdf_generator.py` → final PDF report generation

## Install
```bash
pip install -r requirements.txt
```

## Run
```bash
streamlit run app.py
```

## What it does
1. Extracts text from both PDFs using PyMuPDF
2. Extracts images from both PDFs
3. Uses rule-based parsing to identify observations
4. Merges inspection findings with thermal evidence
5. Generates a structured DDR as JSON
6. Exports a client-ready PDF with supporting images

## Notes
- No external API key is required.
- This version is designed to work on similar reports, but you can improve the parsing rules later.
- Good for assignment submission because it demonstrates workflow thinking, document extraction, and structured output generation.
