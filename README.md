# 📊 Pakistan Demographic Survey (PDS) 2020 Dashboard

This dashboard visualizes data from the **Pakistan Bureau of Statistics (PBS)** Demographic Survey 2020.

### Key Features:
* **Microdata Explorer:** Analyze Births, Deaths, and Fertility datasets.
* **Geographic Mapping:** Visualizes demographic density across Pakistan's provinces.
* **Advanced Cross-Tabulation:** Compare two variables (e.g., Mother's Age vs. Birth Place) with heatmaps and excel exports.

**Source:** [Pakistan Bureau of Statistics - PDS](https://www.pbs.gov.pk/pds/)

## Run locally
```
pip install -r requirements.txt
streamlit run app.py
```

## Deploy (Streamlit Community Cloud)
Main file path: `app.py`. Keep all CSV files in the same folder as `pds.py`.
