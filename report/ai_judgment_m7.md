# AI Judgment and Validation Report (M7)

## 1. Where AI Helped

AI tools were used as an assistance tool during the analysis and development process. They helped with:

- Structuring the M1–M7 analysis and deliverables.
- Developing and reviewing Python data-processing logic.
- Checking statistical calculations and experiment results.
- Preparing SQL queries and interpreting business metrics.
- Improving the Streamlit dashboard layout and functionality.
- Drafting business recommendations and documentation.

## 2. How Results Were Verified

AI-generated suggestions and calculations were checked against the source datasets and independently executed Python scripts.

The following validation steps were performed:

- Re-ran the analysis using the source CSV files.
- Compared individual question scripts Q1–Q12 with the main `pipeline/test_build.py` pipeline.
- Checked raw rows, test-order exclusions, exact duplicates and repeated order IDs.
- Cross-checked city-level GMV, night-order counts and contribution margins.
- Verified experiment-group results and the 14.85% night-order lift.
- Checked the generated dashboard datasets and tested dashboard filters.

## 3. Errors Identified and Corrected

An initial calculation used a 56-night window instead of the correct 57-night window. This affected fixed night-store cost allocation and contribution margin calculations.

The analysis was corrected to use 57 nights. The final night contribution margin after store costs is ₹-25.63 per order.

Another important interpretation correction was distinguishing refund value rate from refund order rate. The reported day and night refund percentages represent refunded GMV as a proportion of gross GMV.

## 4. Human Judgment and Limitations

AI-generated outputs were not accepted without checking them against the data.

Human review was necessary for:
- Choosing the correct IST timestamp treatment.
- Reviewing duplicate and repeated order IDs.
- Matching refund records to original orders.
- Confirming the fixed store-cost allocation window.
- Interpreting experiment uplift alongside contribution margin.

The experiment shows increased night-order activity, but the lower contribution margin per assigned user in the free-delivery group means that increased order volume should not automatically be treated as improved profitability.

## 5. Conclusion

AI helped accelerate coding, analysis, validation and documentation. Final business conclusions were based on executed analysis outputs and cross-checks rather than unverified AI-generated suggestions.