# Incident Analysis: Cloudflare — Global network outage

- **Date:** 2025-11-18
- **Source:** https://blog.cloudflare.com/18-november-2025-outage/

1. ## Summary
- **What failed:** Cloudflare's core proxy system failed due to an oversized Bot Management feature configuration file crashing proxy workers, which triggered widespread HTTP 5xx errors across core CDN and security services, Workers KV, Access, and the Dashboard.
- **When:** November 18, 2025, starting at 11:20 UTC (database change deployed at 11:05 UTC).
- **Duration:** Core traffic was largely flowing by 14:30 UTC; all systems were fully functioning by 17:06 UTC (Total duration: approximately 5 hours and 46 minutes from initial change to complete recovery).
- **Who was affected:** Internet users trying to access Cloudflare customers' sites (encountered error pages), Cloudflare customers, users unable to log into the Dashboard or use Turnstile, and users experiencing authentication failures on Cloudflare Access.

2. ## Timeline
- **11:05 UTC:** "Database access control change deployed."
- **11:20 UTC:** "Cloudflare's network began experiencing significant failures to deliver core network traffic."
- **11:28 UTC:** "Deployment reaches customer environments, first errors observed on customer HTTP traffic."
- **11:31 UTC:** "The first automated test detected the issue..."
- **11:32 UTC:** "...and manual investigation started..."
- **11:35 UTC:** "...The incident call was created at 11:35."
- **11:30 to 13:10 UTC:** First period of Turnstile/dashboard impact due to Workers KV degradation.
- **13:04 / 13:05 UTC:** "Workers KV and Cloudflare Access bypass implemented — impact reduced." / Rollback initiated for Access.
- **13:37 UTC:** "Work focused on workflow of the Bot Management configuration file to a last-known-good-version."
- **14:24 UTC:** "Stopped creation and propagation of new Bot Management configuration files." and "Test of new file complete."
- **14:30 UTC:** "Main impact resolved. Downstream impacted services started observing reduced errors."
- **14:40 to 15:30 UTC:** Second period of dashboard impact due to login retry backlogs.
- **15:30 UTC:** Control plane concurrency scaled up, restoring dashboard availability.
- **17:06 UTC:** "All services resolved. Impact ends. All downstream services restarted and all operations fully restored."

3. ## 5-Why Analysis
- **Why 1:** Why did the proxy servers panic and return HTTP 5xx errors?
  - *Quote:* "When the bad file with more than 200 features was propagated to our servers, this limit was hit — resulting in the system panicking. The FL2 Rust code that makes the check and was the source of the unhandled error is shown below: ... called Result::unwrap() on an Err value"
- **Why 2:** Why did the feature file contain more than 200 features, exceeding the system limit?
  - *Quote:* "A change in our underlying ClickHouse query behaviour... caused it to have a large number of duplicate 'feature' rows. This changed the size of the previously fixed-size feature configuration file..."
- **Why 3:** Why did the ClickHouse query suddenly generate a large number of duplicate rows?
  - *Quote:* "Since users already have implicit access to underlying tables in r0, we made a change at 11:05 to make this access explicit, so that users can see the metadata of these tables as well... the query above started returning 'duplicates' of columns because those were for underlying tables stored in the r0 database."
- **Why 4:** Why did the query pull columns from the underlying `r0` database instead of just the `default` database?
  - *Quote:* "Unfortunately, there were assumptions made in the past, that the list of columns returned by a query like this would only include the 'default' database... Note how the query does not filter for the database name."
- **Why 5:** Why did query logic rely on implicit assumptions without database-name filtering when database access controls were modified?
  - *Quote:* "Hardening ingestion of Cloudflare-generated configuration files in the same way we would for user-generated input" (Systemic design gap where internal configuration generators lacked robust schema validation and input sanitization boundaries against database metadata changes).

4. ## Process Gaps
- **Configuration management:** A database permissions change was deployed to production without accounting for how it would alter the output schema of queries used by downstream systems.
- **Testing & validation:** The configuration generation pipeline lacked automated validation to catch malformed, oversized, or duplicate-heavy feature files before global propagation.
- **Architecture / blast radius:** Hard-coded memory preallocation limits (`unwrap()` on array/feature bounds checks) in the proxy engine transformed an invalid configuration file into a global panic and crash instead of gracefully rejecting the bad config.
- **Detection & observability:** The system initially generated fluctuating good/bad files because queries hit different parts of a gradually updated ClickHouse cluster, which delayed proper diagnosis and led engineers to wrongly suspect a hyper-scale DDoS attack.

5. ## CAPA Table

| ID | Type (Corrective/Preventive) | Action | Gap Addressed | Owner Role | Priority | Verification |
|---|---|---|---|---|---|---|
| CAPA-01 | Corrective | Stop creation/propagation of the bad feature file and manually insert a known good file into the distribution queue. | Incident response & recovery | SRE / Incident Response Team | P0 | Verified 5xx error rates returned to normal baseline at 17:06 UTC. |
| CAPA-02 | Preventive | Harden ingestion of Cloudflare-generated configuration files in the same way as user-generated input. | Testing & validation / Configuration management | Engineering Team | High | Not specified in provided source |
| CAPA-03 | Preventive | Enable more global kill switches for features. | Architecture / blast radius | Engineering Team | High | Not specified in provided source |
| CAPA-04 | Preventive | Eliminate the ability for core dumps or other error reports to overwhelm system resources (CPU/memory consumption). | Architecture / blast radius | Engineering Team | High | Not specified in provided source |
| CAPA-05 | Preventive | Review failure modes for error conditions across all core proxy modules (e.g., replacing unhandled `unwrap()` panics with graceful rejection). | Architecture / blast radius | Engineering Team | High | Not specified in provided source |

6. ## What If This Hit Us?
*Impact on a dependent SaaS product:* If a SaaS product depended on this provider, our application would experience immediate global unavailability due to core HTTP routing failures (widespread 5xx error pages for end users), total authentication breakage via Cloudflare Access/login paths, and failure of internal edge features like bot protection and key-value storage (Workers KV). Our customers would be entirely unable to access our platform, and our control plane/dashboards would fail under login retry storms.

*3 Concrete Preventive Actions:*
1. **Implement Multi-CDN or Provider Independence:** Maintain a secondary, independent routing or DNS failover strategy to bypass a single edge provider during catastrophic core network failures.
2. **Strict Schema Validation at the Edge:** Program our application ingestion and proxy layers to validate incoming configuration or feature payloads against strict boundaries (rejecting files exceeding expected sizes or feature counts rather than panicking/crashing).
3. **Graceful Degradation Fallbacks:** Design application components that rely on edge services (like bot scores or KV stores) to fail open or degrade gracefully with cached local fallbacks rather than propagating 5xx errors to end users when edge control planes fail.