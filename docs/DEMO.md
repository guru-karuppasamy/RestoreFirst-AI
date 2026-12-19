# 2-minute evaluator demonstration
1. Launch at http://127.0.0.1:8003. Load demo flood. Explain that the road is blocked, electrical substation and drainage pump are physically damaged, and only hospital/telecom are available on backup.
2. Click Add asset. Register a fictional clinic that depends on power and needs road access. Show its QR. Scan or open report, submit undamaged/offline/confirmed dependency failure. Show the eighth asset appearing in the dependency graph.
3. Generate plan with ₹2 lakh, 2 teams, 12h. With the new clinic, 7/8 are available at horizon, with ₹1.6 lakh future spend. For the unmodified seven-asset demo, the corresponding result is 6/7. Compare table with lowest-cost-first and shortest-repair-first; ties are valid.
4. Move slider. Show how the road clearance allows substation repair and undamaged services recover.
5. Mark road completed; the cost ledger records ₹40,000, the graph changes, and the remaining plan is regenerated. Mark power completed; total committed ₹160,000. Increase total budget to ₹230,000, plan and complete drainage.
6. Export the JSON result. Historical ML duration context is optional and is not used to invent repairs. State the assumptions and limits.
