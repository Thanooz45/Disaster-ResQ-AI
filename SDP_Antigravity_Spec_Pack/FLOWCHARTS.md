# SDP — Simple Stage Flowcharts

These diagrams are both an explanation and a minimum set of end-to-end workflows. Demo and real integrations must share the same review gates.

## Phase 1 — Intelligence and cost optimisation

### 1. Create event and prepare evidence

```mermaid
flowchart TD
 A([Start]) --> B[Create flood event]
 B --> C{Evidence available?}
 C -->|Upload| D[Validate image or map file]
 C -->|Demo| E[Load labelled sample scenario]
 D --> F{File supported and valid?}
 F -->|No| G[Show error and keep event unchanged]
 G --> D
 F -->|Yes| H[Save file and source details]
 E --> I[Show demo data label]
 H --> J[Show evidence as ready]
 I --> J
 J --> K([Ready for analysis])
```

### 2. Flood detection and human review

```mermaid
flowchart TD
 A([Evidence ready]) --> B{Compatible model configured?}
 B -->|No| C[Show unavailable or labelled demo result]
 B -->|Yes| D[Run flood segmentation job]
 D --> E{Job succeeded?}
 E -->|No| F[Show failure and preserve evidence]
 E -->|Yes| G[Save affected-area geometry and model provenance]
 C --> H[Analyst reviews map and source details]
 F --> H
 G --> H
 H --> I{Accept or edit boundary?}
 I -->|Reject| J[Record rejection reason]
 I -->|Accept/edit| K[Save reviewed boundary version]
 J --> L([Detection review complete])
 K --> L
```

### 3. Impact, risk and priority

```mermaid
flowchart TD
 A([Reviewed affected area]) --> B[Intersect with population and facility layers]
 B --> C[Calculate approximate exposure with source dates]
 C --> D{Risk data/model available?}
 D -->|No| E[Show baseline or unavailable with caveat]
 D -->|Yes| F[Calculate versioned risk estimate]
 E --> G[Score known priority components]
 F --> G
 G --> H{Any valid components?}
 H -->|No| I[Mark unscored and explain missing inputs]
 H -->|Yes| J[Renormalize known weights and calculate score]
 J --> K[Rank areas and show component coverage]
 I --> L[Coordinator reviews and may override with reason]
 K --> L
 L --> M([Reviewed priority list])
```

### 4. Cost optimisation plan

```mermaid
flowchart TD
 A([Reviewed priorities]) --> B[Enter demand, stock, depots, costs and budget]
 B --> C[Validate units, currency and quantities]
 C --> D{Inputs valid?}
 D -->|No| E[Show fields to correct]
 E --> B
 D -->|Yes| F[Run constrained allocation solver]
 F --> G{Feasible solution?}
 G -->|No| H[Show unmet demand and conflicting constraints]
 G -->|Yes| I[Show allocation, cost and solver status]
 H --> J[Compare or revise scenario]
 I --> J
 J --> K{Coordinator accepts plan?}
 K -->|No| B
 K -->|Yes| L[Save reviewed plan and audit entry]
 L --> M([Phase 1 complete])
```

## Phase 2 — Response coordination

### 5. Team allocation and route recommendation

```mermaid
flowchart TD
 A([Reviewed plan and response tasks]) --> B[Check team skills, status, capacity and location freshness]
 B --> C[Generate team assignment proposals]
 C --> D[Explain matches, exclusions and uncovered tasks]
 D --> E{Coordinator reviews proposal}
 E -->|Edit/reject| F[Revise teams or task requirements]
 F --> C
 E -->|Approve| G[Record human approval]
 G --> H{Road graph/provider and closure data available?}
 H -->|No| I[Show route unavailable; request local verification]
 H -->|Yes| J[Suggest route with source and timestamp]
 J --> K[Human verifies route; system does not claim safety]
 I --> L([Coordination plan ready for people])
 K --> L
```

### 6. Alert review and send

```mermaid
flowchart TD
 A([Coordinator selects reviewed facts]) --> B[Draft alert with audience and expiry]
 B --> C[Show sources, data mode and message preview]
 C --> D{Approver approves?}
 D -->|No| E[Edit or cancel draft]
 E --> B
 D -->|Yes| F[Record approval and message hash]
 F --> G{Provider enabled and send confirmed now?}
 G -->|No| H[Keep as approved draft or mock outbox]
 G -->|Yes| I[Send once using idempotency key]
 I --> J[Record provider result and audit entry]
 H --> K([Alert status visible])
 J --> K
```

## Entire project — end-to-end

```mermaid
flowchart LR
 A([Start]) --> B[Create event]
 B --> C[Upload evidence or select labelled demo]
 C --> D[Detect/map affected area]
 D --> E[Analyst reviews boundary]
 E --> F[Estimate exposed people and facilities]
 F --> G[Assess risk and rank priorities]
 G --> H[Optimise resource plan and cost]
 H --> I[Coordinator reviews plan]
 I --> J{Phase 2 enabled?}
 J -->|No| K[Save Phase 1 decision-support report]
 J -->|Yes| L[Propose team allocation]
 L --> M[Review route suggestions]
 M --> N[Draft and approve alerts]
 N --> O[Human confirms any external send]
 O --> P[Track updates and audit history]
 P --> Q([Close or update event])
 K --> Q
```
