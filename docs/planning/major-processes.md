# Major Processes List


The local producers marketplace runs on seven major business processes. They take a producer from joining the platform, through a customer's order, to the producer being paid. Multi-vendor checkout and payment (Use Case 2) is the central process, because it is where the marketplace creates value for the customer and for its producers (Dumas et al., 2013).

## Major processes

| No. | Process | What it covers | Main actors | Scope |
|---|---|---|---|---|
| 1 | Producer registration and onboarding | A producer applies, is checked and approved, and sets up a shop profile | Producer, marketplace admin | Inter-organisational |
| 2 | Product listing and stock management | Producers add products, set prices and keep stock levels up to date | Producer, system | Functional |
| 3 | Customer browsing and ordering | The customer searches products from several producers and builds a basket | Customer, system | Cross-functional |
| 4 | Multi-vendor checkout and payment (Use Case 2) | Stock is checked, the order is confirmed, and one payment is taken through an external provider | Customer, system, payment provider | Inter-organisational |
| 5 | Order fulfilment | Each producer is told about its part of the order, then packs it for delivery or collection | Producer, customer | Inter-organisational |
| 6 | Cancellations and refunds | A declined payment, a customer cancellation or a failed step reverses the order and refunds any payment taken | Customer, system, payment provider | Inter-organisational |
| 7 | Producer settlement | The marketplace pays each producer for its sales, usually once a month | Marketplace finance, producers | Enterprise-wide |

Processes 3 to 6 make up the main customer journey. Processes 1, 2 and 7 support it. Every process is managed through the same BPM lifecycle: identified, discovered, analysed, redesigned, implemented in Camunda 8 and then monitored.

## References

Dumas, M., La Rosa, M., Mendling, J. and Reijers, H.A. (2013) Fundamentals of business process management. Berlin, Heidelberg: Springer. Available at: https://doi.org/10.1007/978-3-642-33143-5 (Accessed: 15 October 2026).