# Incident Analysis: Cloudflare — Partial network outage (~25 min)

- **Date:** 2025-12-05
- **Source:** https://blog.cloudflare.com/5-december-2025-outage/

1. ## Summary (what failed, when, duration, who was affected)
- **What failed:** A portion of Cloudflare's network experienced significant failures after a configuration change to disable an internal WAF testing tool interacted with a legacy proxy (FL1) rules engine bug, resulting in HTTP 500 errors.
- **When:** December 5, 2025, starting at 08:47 UTC.
- **Duration:** Approximately 25 minutes (resolved at 09:12 UTC).
- **Who was affected:** A subset of customers accounting for approximately 28% of all HTTP traffic served by Cloudflare (specifically those using the older FL1 proxy AND having the Cloudflare Managed Ruleset deployed).

2. ## Timeline (chronological trigger -> detection -> mitigation -> recovery with timestamps from text)
- **08:47 UTC (INCIDENT start):** Configuration change deployed and propagated to the network.
- **08:48 UTC (Full impact):** Change fully propagated.
- **08:50 UTC (INCIDENT declared):** Automated alerts triggered.
- **09:11 UTC (Change reverted):** Configuration change reverted and propagation started.
- **09:12 UTC (INCIDENT end):** Revert fully propagated, all traffic restored, incident resolved (~25 minutes total impact).

3. ## 5-Why Analysis (Why 1 through Why 5; each step MUST include a short quote or section reference from the text, and stop at a systemic/process/design cause—not human error)
- **Why 1:** Why did customers receive HTTP 500 errors? 
  - *Quote/Reference:* Code execution in the FL1 proxy reached a Lua exception: `attempt to index field 'execute' (a nil value)`.
- **Why 2:** Why did the Lua code encounter a nil value when attempting to index 'execute'? 
  - *Quote/Reference:* "When the killswitch was applied, the code correctly skipped the evaluation of the execute action, and didn’t evaluate the sub-ruleset pointed to by it. However, an error was then encountered while processing the overall results... because the rule had been skipped, the rule_result.execute object did not exist."
- **Why 3:** Why did skipping an execution rule cause the system to crash rather than gracefully handle the missing object? 
  - *Quote/Reference:* "This is a straightforward error in the code, which had existed undetected for many years. This type of code error is prevented by languages with strong type systems."
- **Why 4:** Why was this vulnerable legacy code path exposed to production traffic via a configuration change? 
  - *Quote/Reference:* "This second change of turning off our WAF rule testing tool was implemented using our global configuration system. This system does not perform gradual rollouts, but rather propagates changes within seconds to the entire fleet of servers..."
- **Why 5:** Why did a configuration change use a global system without safety guardrails or gradual rollouts, causing instant fleet-wide impact? 
  - *Quote/Reference:* "Similar to how we slowly deploy software with strict health validation, data used for rapid threat response and general configuration needs to have the same safety and blast mitigation features. This includes health validation and quick rollback capabilities among other things... unfortunately, we have not finished deploying them yet." (Systemic lack of advanced rollout, validation, and fail-open controls for configuration data planes).

4. ## Process Gaps (list each gap with its exact category from the allowed list and why it applies)
- **Configuration management:** The global configuration system propagated changes within seconds to the entire fleet without performing gradual rollouts or safety checks.
- **Architecture / blast radius:** The legacy FL1 proxy architecture used weak typing and lacked "Fail-Open" error handling, meaning a configuration-induced skip resulted in hard-fail HTTP 500 errors across a major data plane component affecting 28% of traffic.
- **Testing & validation:** The internal WAF testing tool did not support the increased buffer size during the initial security mitigation rollout, necessitating the secondary configuration change that triggered the bug.

5. ## CAPA Table (Markdown table with columns: ID | Type (Corrective/Preventive) | Action | Gap Addressed | Owner Role | Priority | Verification)
| ID | Type (Corrective/Preventive) | Action | Gap Addressed | Owner Role | Priority | Verification |
|---|---|---|---|---|---|---|
| CAPA-01 | Preventive | Implement Enhanced Rollouts & Versioning for rapid threat response and general configuration data | Configuration management | Engineering / Control Plane Team | High | Successful gradual rollout simulation with automated health validation |
| CAPA-02 | Preventive | Deploy "Fail-Open" Error Handling across all critical Cloudflare data-plane components to default to known-good states on config/rule errors | Architecture / blast radius | Data Plane Engineering Team | High | Automated fault injection testing confirming traffic passes without 500 errors on invalid/missing config objects |
| CAPA-03 | Corrective | Lock down all network changes until improved mitigation, rollback, and safety systems are deployed | Configuration management / Blast radius | Operations / SRE Team | High | Compliance audit ensuring change freeze is enforced |

6. ## What If This Hit Us? (impact on a SaaS product depending on this provider + 3 concrete preventive actions)
- **Impact on a dependent SaaS product:** If our SaaS product relied on this provider, up to 28% of our incoming HTTP traffic would abruptly fail with HTTP 500 errors. Users attempting to access our application would experience complete service unavailability, leading to failed API calls, broken web interfaces, immediate customer disengagement, and potential SLA breaches.
- **3 concrete preventive actions:**
  1. *Multi-CDN / Multi-Provider Strategy:* Implement a secondary provider or DNS-based failover routing layer to automatically shed traffic away from the impacted provider if HTTP 500 error rates spike.
  2. *Resilient Client-Side Retries & Caching:* Design client applications and API gateways to gracefully handle edge/proxy outages with exponential backoffs and serve stale cache/fallback pages where applicable.
  3. *Synthetic Edge Monitoring:* Maintain independent, external synthetic monitoring probes that test core application paths outside the primary provider's control plane to detect upstream edge failures instantly.