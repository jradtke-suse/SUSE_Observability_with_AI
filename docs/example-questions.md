# Example questions

Real questions asked through [Kit](../README.md#3-configure-kit-on-the-mac), with every answer checked
against the raw data from SUSE Observability. Tested on 2026-12-24 with `nemotron-3.5-lightning` on
one DGX Spark, against a homelab. Most questions were asked once, so treat this as a guide to what
works, not a benchmark.

## What we learned

- **Name the monitor and ask for one thing.** Narrow questions took about 15 to 40 seconds. Some broad
  ones took minutes, or had not finished when we stopped them.
- **Do not trust counts from the monitor overview.** The model often reads the wrong column and reports
  healthy checks as critical.
- **Treat advice as a suggestion.** The model can be right about what is failing and wrong about why.

## Questions that worked

| Ask | Answer | Checked |
|---|---|---|
| Use the certificate expiration monitor. How many certificates are critical, and in which cluster and namespace are they? | 20, all in `harvester-system` on the `harvester` cluster, listed by name | Correct, all 20 listed |
| Use the namespace health monitor. Which namespaces are critical? Just list them. | `vms-apps`, `vms-observability`, `harvester-system` | Correct |
| Which volumes does the orphaned persistent volumes monitor flag right now? | One volume, in `vms-observability` | Correct |
| How many checks are critical right now, and which monitors do they come from? | 44: 21 volume usage, 20 certificates, 3 namespaces | Correct |
| Call monitors_overview once with critical set to true. Is any node monitor in that list? | No | Correct, but one count it added was wrong |

Correct does not mean complete:

- The model called the 20 certificates "critically expired". They were fine. They are internal KubeVirt and
  CDI certificates that last only 1 to 7 days, so this monitor always sees them as close to expiring. We
  checked the dates on the cluster and saw them renew themselves on schedule.
- For the unused volume, it passed on advice to delete it. Make sure nothing needs a volume first.

## Questions that went wrong

### Healthy nodes reported as critical

> List the monitors that are firing. Are any of them about nodes?

The model said four node monitors were firing, with 7 nodes critical in each. **All 7 nodes were healthy.**
The overview table starts with these columns:

```
clearCount,criticalCount,deviatingCount,flappingCount,...,name
7,0,0,0,...,Node Memory Pressure
```

The 7 is `clearCount`, the number of *healthy* checks. The model read it as critical.

We tried a system prompt explaining the columns. In two runs, the model then correctly said that no node
monitors were firing, but still got other counts wrong. We do not recommend relying on it.

**Instead:** ask about one monitor at a time. The model then looks up the failing checks themselves, and
those answers were correct.

### A cause that was not there

> Which namespaces are unhealthy right now, and what is causing it?

The model missed one of the three critical namespaces, reported 24 critical volumes instead of 21, and
advised freeing disk space. In this lab those alerts are false alarms: the volumes are raw virtual
machine disks, which this monitor cannot measure.

**Instead:** ask *which* first, then ask about one namespace at a time. Check the cause yourself.

### A list with items missing

> Which TLS certificates have expired or expire soon? Group them by cluster and namespace.

The model said 20, which is right, but listed only 18. It also took about three minutes, while other
questions were running.

**Instead:** use the narrower certificate question above, and compare the length of the list with the
number.

## Checking an answer

Look at the tool output Kit shows above the answer, or open the same monitor in the SUSE Observability
UI. For numbers you need to rely on, use the [observability brief](observability-brief.md): its tables and
counts come straight from SUSE Observability, never from the model.

Ask one question at a time. Several at once slow each other down on a single Spark.
