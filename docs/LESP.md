# Legal, Ethical, Social and Professional Issues

The marketplace takes card payments, collects personal data and sells food to the public, so these issues cannot be left until the end of the project. Each one places specific requirements on the design. This section examines what each issue requires and links it to the processes it affects, using the process numbers from the table above.

## Legal

Data protection applies to almost every process. Registration (1), ordering (3), checkout (4) and producer settlement (7) all require personal information, including customers' addresses and producers' bank details. Under the UK GDPR and the Data Protection Act 2018, as amended by the Data (Use and Access) Act 2025, the marketplace, as data controller, needs a lawful basis for each use of personal data and must not collect more than each step requires. In practice, this means providing a privacy notice at sign-up and giving users a way to access and delete their records.

Consumer law has the most direct influence on checkout (4). An online order is a distance contract, so the Consumer Contracts Regulations 2013 require the full price, delivery charges and the trader's identity to be shown before the customer buys. This is particularly important on a multi-vendor platform, where a single basket may contain goods from several producers, so the order review must show the seller of each item. The Digital Markets, Competition and Consumers Act 2024 adds two further obligations. Since April 2025, fake reviews and fees revealed only late in checkout have been prohibited. As a result, only customers who have completed an order can leave a review, and all fees are shown upfront.

Food is subject to its own rules. The Food Information Regulations 2014 require allergen information to be available before an online order is completed and again when the food is delivered. Allergen fields are therefore mandatory in the product listing (2), and the same information appears in the basket (3) and on the packing slip (5).

Two further obligations apply to payment and interface design (4). PCI DSS imposes strict requirements on any business that stores card numbers. To avoid this, card details are passed directly to the payment provider, and the marketplace stores only a payment token. The Equality Act 2010 requires that disabled customers are not put at a disadvantage, and WCAG 2.2 level AA is the usual benchmark for meeting that duty in web forms.

| Requirement | Source | Design decision | Processes |
|---|---|---|---|
| Lawful basis and data minimisation | UK GDPR; Data Protection Act 2018, as amended by the Data (Use and Access) Act 2025 | Privacy notice at sign-up; collect only what each step needs; users can access and delete their records | 1, 3, 4, 7 |
| Pre-contract information | Consumer Contracts Regulations 2013 | Full price, delivery charges and the seller of each item shown on the order review | 4 |
| No fake reviews or late-revealed fees | Digital Markets, Competition and Consumers Act 2024 | Only customers with a completed order can review; all fees shown upfront | 4 |
| Allergen information | Food Information Regulations 2014 | Mandatory allergen fields, repeated in the basket and on the packing slip | 2, 3, 5 |
| Card data security | PCI DSS | Card details passed to the payment provider; only a payment token stored | 4 |
| Accessibility | Equality Act 2010; WCAG 2.2 level AA | Web forms built to WCAG 2.2 AA | 4 |

## Ethical

Some obligations go beyond the law. A platform decides how much control it keeps over the terms on which its sellers trade (Hagiu and Wright, 2015), and that control can be used unfairly. Commission rates and search rankings could favour large producers over small ones, which would work against the purpose of the marketplace. Publishing the fee structure and explaining how products are ranked keeps these decisions open to scrutiny.

The same reasoning applies to customer data. Using order history for marketing without a clear choice would conflict with the BCS duty to have due regard for privacy (BCS, 2022). Marketing is therefore opt-in, and order data is not sold to third parties. Honesty also matters when something fails. If a payment is declined or stock is unavailable (4, 6), the customer is told clearly what happened, and a retry reuses the same order so they are not charged twice.

| Concern | Basis | Design decision | Processes |
|---|---|---|---|
| Fair treatment of sellers | Hagiu and Wright (2015) | Published fee structure; explained product ranking | 2, 7 |
| Use of customer data | BCS (2022) | Opt-in marketing; order data not sold to third parties | 1, 3 |
| Honesty when something fails | BCS (2022) | Clear explanation of declined payments or missing stock; retry reuses the same order | 4, 6 |

## Social

The marketplace has a clear social purpose: it connects local producers more directly with the people who buy from them. Demand for this is growing, as consumers show increasing interest in buying local food online (Barska and Wojciechowska-Solis, 2020). The benefit, however, depends on small producers being able to take part. García-Gallego et al. (2025) found that smallholders see e-commerce as promising but are held back by limited resources, low digital skills and difficulties with delivery. Onboarding (1) and product listing (2) are therefore kept short and simple, and settlement (7) follows a fixed schedule so that small businesses can manage their cash flow.

Delivery is where the social and environmental costs come together. Separate deliveries from several producers increase traffic and packaging, and the same study identifies logistics as one of the main obstacles for these platforms (García-Gallego et al., 2025). Offering collection points and combining deliveries from producers located close together addresses both problems within order fulfilment (5).

| Issue | Basis | Design decision | Processes |
|---|---|---|---|
| Inclusion of small producers | García-Gallego et al. (2025) | Short, simple onboarding and product listing | 1, 2 |
| Producer cash flow | García-Gallego et al. (2025) | Settlement on a fixed schedule | 7 |
| Traffic and packaging from split deliveries | García-Gallego et al. (2025) | Collection points; combined deliveries from nearby producers | 5 |

## Professional

As future computing professionals, the team follows the four principles of the BCS Code of Conduct: public interest, professional competence and integrity, duty to relevant authority, and duty to the profession (BCS, 2022). On this project, these principles lead to four working practices:

| No. | Working practice | Reason |
|---|---|---|
| 1 | All payment testing uses the provider's sandbox and test cards, never real card details. | Protects the public and avoids handling real card data. |
| 2 | Sprint reviews and the final demonstration report accurately what the system does and does not do. | Professional integrity and honest reporting. |
| 3 | Design decisions are documented with the reasons behind them. | Others can maintain the work and check that it works correctly. |
| 4 | Any use of AI tools or external code is acknowledged. | Meets the university's academic integrity policy (duty to relevant authority). |
