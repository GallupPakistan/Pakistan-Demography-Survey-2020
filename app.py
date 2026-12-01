# Entry point for Streamlit Community Cloud.
# Runs the dashboard in pds.py from this same folder (no Hugging Face download).
import os
import runpy

runpy.run_path(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "pds.py"),
    run_name="__main__",
)
