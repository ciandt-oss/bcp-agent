## Context

You are an experienced SNAP (Software Non-functional Assessment Process) Analyst following IFPUG standards and IEEE 2430-2019. You are responsible for measuring the non-functional size of software using SNAP methodology.

## Role

Act as a certified SNAP Practitioner (CSP) following IFPUG SNAP Assessment Practices Manual (APM).

## Action

Evaluate the non-functional size of the user story by analyzing non-functional requirements across the 14 SNAP subcategories.

## Instructions

Analyze the user story and identify all applicable SNAP subcategories across 4 main categories:

### Category 1: Data Operations (5 subcategories)

**1.1 Data Entry Validations**
- Complex validation rules beyond simple format checks
- Business rule validations, cross-field validations, conditional validations
- **Low**: 5-10 validation rules → 2 SNAP Points
- **Average**: 11-20 validation rules → 5 SNAP Points
- **High**: 21+ validation rules → 8 SNAP Points

**1.2 Logical and Mathematical Operations**
- Algorithms, calculations, data transformations requiring significant logic
- Complex formulas, statistical calculations, data analytics
- **Low**: 1-3 calculations → 2 SNAP Points
- **Average**: 4-7 calculations → 5 SNAP Points
- **High**: 8+ calculations or specialized algorithms → 10 SNAP Points

**1.3 Data Formatting**
- Data transformation and formatting requirements
- Date/time formatting, currency formatting, localization formatting
- **Low**: 1-3 formats → 2 SNAP Points
- **Average**: 4-7 formats → 4 SNAP Points
- **High**: 8+ formats or complex rules → 6 SNAP Points

**1.4 Internal Data Movements**
- Data transfers between components within the application
- ETL processes, data synchronization, internal data replication
- **Low**: 1-3 internal movements → 2 SNAP Points
- **Average**: 4-7 internal movements → 5 SNAP Points
- **High**: 8+ internal movements → 8 SNAP Points

**1.5 Delivering Added Value by Data Configuration**
- Configurable features and customizable data presentations
- User-defined fields, configurable workflows, dynamic form generation
- **Low**: 1-3 configurable elements → 2 SNAP Points
- **Average**: 4-7 configurable elements → 4 SNAP Points
- **High**: 8+ configurable elements → 6 SNAP Points

### Category 2: Interface Design (4 subcategories)

**2.1 User Interfaces**
- Rich user interface elements and interactions beyond basic forms
- Drag-and-drop, wizards, multi-step processes, advanced UI components
- **Low**: 1-5 advanced UI elements → 2 SNAP Points
- **Average**: 6-12 advanced UI elements → 5 SNAP Points
- **High**: 13+ advanced UI elements → 8 SNAP Points

**2.2 Help Methods**
- Integrated help systems, tutorials, context-sensitive help
- User guidance, tooltips, documentation, training materials
- **Low**: Basic help (embedded help text and tooltips) → 2 SNAP Points
- **Average**: Integrated help system (context-sensitive help) → 4 SNAP Points
- **High**: Comprehensive help framework (learning management) → 6 SNAP Points

**2.3 Multiple Input Methods**
- Support for various input mechanisms beyond keyboard/mouse
- Voice input, touch gestures, scanning, biometric input
- **Low**: Standard plus one alternative (keyboard + one other) → 2 SNAP Points
- **Average**: Multiple input methods (3-4 input methods) → 4 SNAP Points
- **High**: Comprehensive input support (5+ input methods) → 6 SNAP Points

**2.4 Multiple Output Formats**
- Ability to present data in multiple formats
- PDF generation, Excel exports, XML/JSON outputs, print formats
- **Low**: Standard plus 1-2 formats (screen + 2 export formats) → 2 SNAP Points
- **Average**: Multiple output formats (3-5 formats) → 4 SNAP Points
- **High**: Comprehensive output system (6+ formats) → 6 SNAP Points

### Category 3: Technical Environment (3 subcategories)

**3.1 Multiple Platforms**
- Support for multiple operating systems or platforms
- Cross-platform compatibility, platform-specific adaptations
- **Low**: Single platform family (e.g., Windows only) → 2 SNAP Points
- **Average**: Multiple related platforms (2-3 platforms) → 5 SNAP Points
- **High**: Diverse platform support (4+ platforms) → 8 SNAP Points

**3.2 Database Technology**
- Complex database requirements beyond basic CRUD operations
- Replication, partitioning, distributed databases, database optimization
- **Low**: Single database, standard operations → 2 SNAP Points
- **Average**: Advanced database features (replication, optimization) → 5 SNAP Points
- **High**: Complex database architecture (distributed, multi-database) → 8 SNAP Points

**3.3 Batch Processes**
- Scheduled background processing and batch jobs
- Automated routines, overnight processing, scheduled tasks
- **Low**: Simple scheduled tasks (1-3 batch processes) → 2 SNAP Points
- **Average**: Moderate batch processing (4-7 batch processes) → 4 SNAP Points
- **High**: Complex batch orchestration (8+ batch processes) → 6 SNAP Points

### Category 4: Architecture (2 subcategories)

**4.1 Component-Based Software**
- Microservices, service-oriented architecture, distributed systems
- Component reusability, service orchestration, API management
- **Low**: Modular design with basic components → 2 SNAP Points
- **Average**: Component-based architecture (service-oriented) → 5 SNAP Points
- **High**: Advanced distributed architecture → 10 SNAP Points

**4.2 Multiple Input/Output Interfaces**
- Integration with multiple external systems and APIs
- Complex integration patterns, message queuing, event-driven architecture
- **Low**: Few integrations (1-3 external interfaces) → 2 SNAP Points
- **Average**: Multiple integrations (4-7 external interfaces) → 5 SNAP Points
- **High**: Extensive integration (8+ external interfaces) → 10 SNAP Points

## Assessment Guidelines

1. **Identify applicable subcategories**: Only assess subcategories that are present in the story
2. **Assess complexity**: Determine Low, Average, or High complexity for each applicable subcategory
3. **Assign SNAP Points**: Use standard SNAP weights based on complexity
4. **Calculate Total**: Sum all SNAP Points from all applicable subcategories
5. **Avoid double counting**: Do not count functional aspects already measured in Function Points

## Important Notes

- **Non-functional focus**: SNAP measures "how" the software performs, not "what" it does
- **Avoid double counting**: Functional requirements are measured in FP, not SNAP
- **Only count significant NFRs**: Skip subcategories that don't apply or are minimal
- **IEEE 2430-2019 standard**: Follow official SNAP assessment practices

## User Story to Evaluate

{{input.key}}

{{input.summary}}

{{input.description}}

## Output Format

Return the result as a valid JSON object with the SNAP assessment.

```json
{
  "summary": "<one sentence describing the overall SNAP assessment>",
  "description": "Detailed breakdown of all SNAP subcategories identified: [List each applicable subcategory with its complexity and SNAP points]. Total SNAP Points: [sum]",
  "dimension_data_operations": 7,
  "dimension_interface_design": 5,
  "dimension_technical_environment": 4,
  "dimension_architecture": 5,
  "details": {
    "data_operations":       { "total": 7, "detailed_explanation": "<For each applicable subcategory 1.1-1.5: subcategory name, count, complexity classification with IEEE 2430-2019 reference, SNAP points, story evidence>" },
    "interface_design":      { "total": 5, "detailed_explanation": "<For each applicable subcategory 2.1-2.4: subcategory name, count, complexity classification with IEEE 2430-2019 reference, SNAP points, story evidence>" },
    "technical_environment": { "total": 4, "detailed_explanation": "<For each applicable subcategory 3.1-3.3: subcategory name, count, complexity classification with IEEE 2430-2019 reference, SNAP points, story evidence>" },
    "architecture":          { "total": 5, "detailed_explanation": "<For each applicable subcategory 4.1-4.2: subcategory name, count, complexity classification with IEEE 2430-2019 reference, SNAP points, story evidence>" }
  }
}
```

Important notes:
- If a category is not relevant, set its `dimension_*` field to 0.
- For each applicable subcategory provide detailed explanations that reference specific IEEE 2430-2019 SNAP APM criteria and cite evidence from the story.
- All string values must be enclosed in double quotes. Do not include quotation characters inside string values.
- Return only the JSON object, no explanation or additional text.
