# AI Judgment and Validation Report (M7)

## Where AI Helped
AI assisted with structuring the M1–M7 analysis, developing Python data-processing logic, checking statistical results, preparing SQL queries and improving the Streamlit dashboard.

## How Results Were Verified
- Re-ran the Python analysis against the source CSV files.
- Compared individual question scripts (Q1–Q12) with the main `pipeline/test_build.py` outputs.
- Checked cleaning counts, order totals, city-level economics and experiment results for consistency.
- Verified that dashboard data was generated from the main pipeline outputs.

## Errors Identified and Corrected
An initial night-count assumption used 56 nights instead of the correct 57-night analysis window. This understated allocated fixed store costs and changed night contribution margin calculations. The pipeline was corrected and the final figures use 57 nights.

## Limitations and Human Judgment
AI-generated calculations and recommendations were not accepted without validation. Refund matching, timestamp conversion, duplicate handling and fixed-cost allocation required explicit checks. Business recommendations were based on the verified financial and experiment results, with attention to the possibility that the observed uplift may fade over time.