import operator
from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field
from dataclasses import dataclass

def take_last(a: Any, b: Any) -> Any:
    """State reducer that retains the latest value in case of concurrent step updates."""
    return b

AgentRole = Literal[
    "product_agent",
    "research_agent",
    "design_agent",
]

class UserApproval(BaseModel):
    approved: bool
    feedback: str = ""

class CodeArtifact(BaseModel):
    """DEPRECATED: Legacy single-file artifact. Kept for backward compatibility."""
    explanation: str = Field(description="A brief explanation of the component structure and choices made.")
    react_code: str = Field(description="The complete React.js code using Tailwind CSS. Must be a single, self-contained component file.")


class FileEntry(BaseModel):
    path: str = Field(description="File path relative to project root e.g. src/App.tsx, src/components/Header.tsx")
    content: str = Field(description="Full source code for this file")


class MultiFileArtifact(BaseModel):
    """Multi-file project output from the Code Agent."""
    explanation: str = Field(description="Brief explanation of the project structure, component architecture, and design decisions.")
    files: list[FileEntry] = Field(
        description="List of all files generated or modified. Never return an empty list."
    )
    dependencies: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Additional npm dependencies used beyond the base template (react, react-dom, lucide-react, "
            "clsx, tailwind-merge are always available). Example: {'recharts': '^2.12.0'}"
        )
    )
    entry_file: str = Field(
        default="src/App.tsx",
        description="The main entry component file path."
    )
    routes: list[dict[str, str]] = Field(
        default_factory=list,
        description="Application navigation routes as per the generated UI (e.g. [{'path': '/', 'label': 'Overview'}, {'path': '/analytics', 'label': 'Analytics'}])."
    )

    @property
    def files_dict(self) -> dict[str, str]:
        """Convert list of FileEntry to dictionary mapping path -> content."""
        if isinstance(self.files, dict):
            return self.files
        res = {}
        for f in self.files:
            if isinstance(f, dict):
                res[f.get("path", "")] = f.get("content", "")
            elif hasattr(f, "path"):
                res[f.path] = f.content
        return res

class RepairTicket(BaseModel):
    file_path: str = Field(
        description="Exact target project file path to create or modify (e.g. 'src/pages/Catalog.tsx', 'src/App.tsx', 'src/components/Sidebar.tsx')."
    )
    ticket_type: Literal["missing_page", "dead_link", "visual_defect", "contrast", "interactivity", "layout"] = Field(
        default="visual_defect",
        description="Category of defect so the orchestrator routes missing_page/dead_link to the Targeted Page Builder and visual/contrast/layout tickets to Visual Refiner."
    )
    severity: Literal["blocking", "polish"] = Field(
        default="blocking",
        description="'blocking' must be fixed before approval; 'polish' is advisory."
    )
    description: str = Field(description="Concise diagnosis of the defect or missing MVP requirement.")
    exact_fix: str = Field(description="Concrete, actionable implementation instruction for this specific file.")


class CriticEvaluation(BaseModel):
    completeness_score: int = Field(
        default=8,
        description="Score 1-10: Does the UI implement all requested sections, MVP pages, domain content, and features with real depth rather than stubs or dead links?"
    )
    visual_craft_score: int = Field(
        default=8,
        description="Score 1-10: Typography hierarchy, visual balance, color contrast, spacing, polish, and clean responsive layout without clipping, overlap, or blank empty boxes."
    )
    interactivity_and_motion_score: int = Field(
        default=8,
        description="Score 1-10: Working interactive states/controls, working nav/nested routes, and faithful execution of any requested animations or custom illustrations."
    )
    page_scores: dict[str, int] = Field(
        default_factory=dict,
        description="Per-route quality score (1-10) for each inspected route (e.g. {'/': 9, '/catalog': 8, '/quizzes': 7})."
    )
    missing_requirements: list[str] = Field(
        default_factory=list,
        description="Concrete requirements, MVP pages, dead nav links, features, or visual elements from the user prompt or blueprint that are missing, stubbed, or overly minimal. Empty list only when fully satisfied."
    )
    is_approved: bool = Field(description="True ONLY if the UI is complete across all MVP pages, visually polished, free of dead links/broken elements/overflow, and faithfully satisfies the user request (all scores >= 7 and missing_requirements empty).")
    issues: list[str] = Field(description="A list of specific visual, completeness, or functional issues found.")
    repair_tickets: list[RepairTicket] = Field(
        default_factory=list,
        description="Structured per-file repair tickets for every blocking issue or missing page."
    )
    repair_instructions: str = Field(description="Concrete, file-specific instructions for the refiner/page-builder on exactly what to expand, create, fix, or restyle.")


class SummaryOutput(BaseModel):
    message: str = Field(description="A friendly, concise summary of the generated UI prototype, highlighting key components and design elements.")
    suggestions: list[str] = Field(default_factory=list, description="3 to 4 actionable, specific follow-up prompts the user can click to iterate or improve the UI (e.g. 'Switch to dark theme', 'Add search and filter bar', 'Make responsive for mobile'). Keep each under 6 words.")





class ClarificationSuggestion(BaseModel):
    title: str = Field(description="Short option title, e.g. 'Component Library Showcase'")
    description: str = Field(description="1-2 sentence description explaining what this option entails")
    payload: dict = Field(
        default_factory=dict,
        description="Structured machine-readable key-value payload returned verbatim upon user selection"
    )


ClarificationCategory = Literal[
    "product_concept",
    "design_aesthetic",
    "features_and_pages",
    "general",
    "brand_identity",
    "design_fork",
]


class DesignForkEvaluation(BaseModel):
    is_design_fork: bool = Field(
        description="True if the user's request is a subjective creative/design fork (e.g. logo redesign, brand concept change, theme overhaul, visual aesthetic alternative) with multiple mutually exclusive valid directions. False if it is a deterministic code change or clear instruction."
    )
    fork_type: Literal["logo_redesign", "theme_overhaul", "layout_variant", "deterministic"] = Field(
        default="deterministic",
        description="The category of design fork, or 'deterministic' if standard code change."
    )
    question: str = Field(
        default="",
        description="The friendly question to present to the user (e.g. 'Choose a brand logo direction for VerveMetrics:')."
    )
    options: list[ClarificationSuggestion] = Field(
        default_factory=list,
        description="2 to 3 distinct, creative, domain-specific design proposals with structured payloads."
    )
    reasoning: str = Field(
        default="",
        description="Brief explanation of why this was or was not classified as a design fork."
    )


class ClarificationRound(BaseModel):
    question: str = Field(description="The friendly, specific question to ask the user")
    category: ClarificationCategory = Field(description="The dimension being clarified")
    suggestions: list[ClarificationSuggestion] = Field(description="3-4 distinct, creative, domain-specific options")
    round: int = Field(default=1, description="Current clarification round (1-indexed)")
    total_estimated_rounds: int = Field(default=2, description="Estimated total rounds (typically 1 to 2)")
    can_skip: bool = Field(default=True, description="Whether the user can skip to immediate build with smart defaults")


class ScopeEvaluation(BaseModel):
    is_scope_clear: bool = Field(
        description=(
            "True if the specifications, product type, design aesthetic, and key features are clear enough "
            "to build a complete, bespoke prototype without blindly guessing or defaulting to an unrelated dashboard. "
            "False if ambiguous, underspecified, or missing critical dimensions."
        )
    )
    clarified_summary: str = Field(
        default="",
        description="A rich, cohesive description synthesizing the product concept, visual style, and key features so far."
    )
    clarification_round: ClarificationRound | None = Field(
        default=None,
        description="Populated with the next targeted question if is_scope_clear is False."
    )


class GuardrailDecision(BaseModel):
    allowed: bool
    reason: str
    sanitized_request: str


ScopeType = Literal["patch", "evolve", "scaffold", "vision_replicate"]
ChangeStrategyType = Literal["surgical", "refactor", "recreate"]
IntentDomainType = Literal[
    "interaction",
    "theme_styling",
    "branding",
    "layout",
    "content_copy",
    "data_model",
    "new_feature"
]


class ChangeRequest(BaseModel):
    intent: str = Field(description="Normalized summary of what the user wants to accomplish.")
    intent_domain: IntentDomainType = Field(
        default="interaction",
        description="The primary domain of the change (interaction, theme_styling, branding, layout, content_copy, data_model, new_feature)."
    )
    target_files: list[str] = Field(default_factory=list, description="Target files identified for modification.")
    target_components: list[str] = Field(default_factory=list, description="Specific UI components targeted (e.g. ['Navbar', 'AdminPage', 'CourseModal']).")
    requested_changes: list[str] = Field(default_factory=list, description="List of concrete changes requested.")
    visual_change: bool = Field(default=False, description="Whether this request alters styling, colors, layout, or typography.")
    behavioral_change: bool = Field(default=False, description="Whether this request adds or alters click handlers, state, or interactions.")
    architectural_change: bool = Field(default=False, description="Whether this request introduces new screens, auth gates, or restructured data models.")
    affects_theme: bool = Field(
        default=False,
        description="True ONLY if user prompt semantically requests changing, toggling, or restyling the color palette or light/dark theme mode. False otherwise."
    )
    affects_branding: bool = Field(
        default=False,
        description="True ONLY if user prompt semantically requests creating, changing, or redesigning the brand logo or application name. False otherwise."
    )


class ChangeImpact(BaseModel):
    affected_files: list[str] = Field(default_factory=list, description="All files impacted directly or indirectly.")
    affected_components: list[str] = Field(default_factory=list, description="All component functions or modules affected.")
    estimated_lines_changed: int = Field(default=20, description="Estimated diff size in lines.")
    affects_state: bool = Field(default=False, description="Whether root or shared state variables must change.")
    affects_data_flow: bool = Field(default=False, description="Whether props or events across component boundaries change.")
    affects_api: bool = Field(default=False, description="Whether backend, Supabase, or external API contracts change.")
    affects_architecture: bool = Field(default=False, description="Whether routing or screen hierarchy changes.")
    reusable_code_available: bool = Field(default=True, description="Whether existing component structures can be reused as-is.")
    existing_structure_useful: bool = Field(default=True, description="Whether the existing architecture remains useful.")
    regression_risk: Literal["low", "medium", "high"] = Field(default="low", description="Risk of breaking existing features.")


class PreservationContract(BaseModel):
    preserve: list[str] = Field(
        default_factory=list,
        description="Files, components, and assets that MUST NOT be touched (e.g. brand logo SVG, auth session, unaffected views)."
    )
    allowed_to_modify: list[str] = Field(
        default_factory=list,
        description="Exact files permitted to be updated by the code generator."
    )
    allowed_to_create: list[str] = Field(
        default_factory=list,
        description="New file paths permitted to be created."
    )
    forbidden_changes: list[str] = Field(
        default_factory=list,
        description="Legacy anti-goals list maintained for backward compatibility."
    )
    lock_theme: bool = Field(
        default=True,
        description="When True, theme mode and color palette are immutable (user did not request theme changes)."
    )
    lock_branding: bool = Field(
        default=True,
        description="When True, brand logo SVG/image and app name are immutable (user did not request logo/branding changes)."
    )
    lock_routes: bool = Field(
        default=True,
        description="When True, application routes and page hierarchy are immutable."
    )


class ChangeStrategyDecision(BaseModel):
    strategy: ChangeStrategyType = Field(
        description="Chosen strategy: 'surgical' (localized patch), 'refactor' (multi-component restructuring), or 'recreate' (total rebuild)."
    )
    impact_score: int = Field(
        default=1,
        description="Numerical impact score from 1 (minimal) to 10 (total reconstruction)."
    )
    regression_risk: Literal["low", "medium", "high"] = Field(
        default="low",
        description="Estimated risk level."
    )
    rationale: str = Field(
        description="Concise rationale for why this strategy was chosen."
    )


class ScopeDecision(BaseModel):
    scope: ScopeType = Field(
        description=(
            "Scope of work: "
            "'patch' for targeted surgical modifications on existing code (toggles, copy, colors, button behaviors, single components); "
            "'evolve' for complex feature additions or architectural extensions requiring Delta Planning (e.g. auth flows, billing, new views); "
            "'scaffold' for brand new projects or explicit project restarts from scratch."
        )
    )
    reason: str = Field(description="Brief rationale for the chosen scope.")
    affected_files: list[str] = Field(
        default_factory=list,
        description="Estimated file paths to modify or create (e.g. ['src/App.tsx', 'src/components/Header.tsx'])."
    )
    feature_summary: str = Field(
        default="",
        description="Concise description of the delta change or feature being requested."
    )
    should_create_logo: bool = Field(
        default=False,
        description="Whether this request specifically asks to customize, create, change, or redesign a brand logo. False by default for follow-ups; True ONLY if explicitly requested."
    )


ScreenshotIntent = Literal["bug_report", "design_reference", "vision_clone"]


class ScreenshotIntentClassification(BaseModel):
    intent: ScreenshotIntent = Field(
        description=(
            "Classified intent of the attached screenshot:\n"
            "- 'bug_report': The screenshot demonstrates a visual bug, rendering defect, styling failure, or missing element on the EXISTING app UI that needs fixing.\n"
            "- 'design_reference': The screenshot is external inspiration, content source, or a visual style reference to reimagine, expand, animate, or incorporate without literal 1:1 cloning.\n"
            "- 'vision_clone': The user explicitly wants a faithful 1:1 pixel/layout replication of the screenshot from scratch."
        )
    )
    reasoning: str = Field(description="Brief explanation of why this intent was chosen based on prompt and image.")
    target_description: str = Field(description="Summary of what the screenshot specifically highlights.")


class VerificationInteraction(BaseModel):
    description: str = Field(description="Human-readable description of the interaction to perform.")
    target: str = Field(description="Semantic CSS selector, test ID, or role (e.g. \"button[title*='Collapse' i]\", \"[data-testid='theme-toggle']\").")
    action: Literal["click", "type", "hover"] = Field(default="click", description="Action to perform.")
    value: str | None = Field(default=None, description="Input value if action is 'type'.")


class VerificationAssertion(BaseModel):
    description: str = Field(description="What should be true after interaction.")
    target: str | None = Field(default=None, description="Target element to inspect.")
    expected: str = Field(description="Expected behavior, state, or absence of errors.")


class VerificationContract(BaseModel):
    feature: str = Field(description="Name of the feature or modification being tested.")
    target_pages: list[str] = Field(
        default_factory=list,
        description="Specific page names/tab labels to navigate to and audit (e.g. ['Settings']). Empty list if the change is verified on the initial view (e.g. header/sidebar logo fix)."
    )
    interactions: list[VerificationInteraction] = Field(default_factory=list, description="Targeted interaction steps to execute.")
    assertions: list[VerificationAssertion] = Field(default_factory=list, description="Concrete assertions to evaluate.")
    visual_checks: list[str] = Field(default_factory=list, description="Visual/layout dimensions to inspect.")
    viewports: list[str] = Field(default_factory=lambda: ["1280x800", "375x812"], description="Viewports to verify.")


class ChangeAnalysis(BaseModel):
    request: ChangeRequest
    impact: ChangeImpact
    strategy: ChangeStrategyDecision
    contract: PreservationContract
    scope_decision: ScopeDecision
    verification_contract: VerificationContract | None = None
    image_intent: ScreenshotIntent | None = Field(
        default=None,
        description=(
            "When screenshots are attached, classify their purpose relative to the existing project:\n"
            "- 'bug_report': Screenshot shows a visual defect or issue on the current app that needs fixing.\n"
            "- 'design_reference': Screenshot is design/style inspiration to adapt into the existing project while preserving the project's identity and domain data.\n"
            "- 'vision_clone': User explicitly wants to discard the existing project and clone the screenshot's entire product from scratch."
        ),
    )
    image_intent_reasoning: str | None = Field(
        default=None,
        description="Brief explanation of why this image_intent was chosen."
    )
    reference_visual_language: str | None = Field(
        default=None,
        description=(
            "Only when image_intent == 'design_reference': a compact description of the reference image's VISUAL LANGUAGE ONLY — "
            "palette (approximate hex values), light vs dark surfaces, corner radii, elevation/shadows, borders, typography scale and weight, "
            "spacing density, iconography style, and layout grammar (e.g. icon-only rail vs labelled sidebar, banded hero strip, card grid rhythm). "
            "Do NOT describe the reference's own text, topics, widgets, people, or data — those are not part of its visual language."
        ),
    )
    restore_from_version: int | None = Field(
        default=None,
        description=(
            "Version number from the Version History to restore content from, when the user asks to bring back, restore, revert, or undo, "
            "or reports that content (screens, sections, charts, cards, tables, etc.) was lost or removed by an earlier change. "
            "Pick the most recent version in which that content still existed. Null otherwise."
        ),
    )
    restore_mode: Literal["content_into_current_design", "full_revert"] | None = Field(
        default=None,
        description=(
            "Only when restore_from_version is set:\n"
            "- 'full_revert': the user wants the whole application back exactly as it was in that version (e.g. 'revert', 'undo', 'go back to v1').\n"
            "- 'content_into_current_design': the user wants the lost content back while keeping the current visual design/other recent changes."
        ),
    )


class InventoryItem(BaseModel):
    name: str = Field(description="Human-readable name of the user-visible element, e.g. 'Monthly Recurring Revenue KPI card'.")
    kind: str = Field(description="Free-form element type in a few words, e.g. 'kpi card', 'line chart', 'data table', 'nav item', 'hero banner', 'form'.")
    screen: str = Field(default="", description="Screen/view/tab where the element appears, e.g. 'Overview'.")
    file: str = Field(default="", description="Source file that renders the element.")
    anchor_text: str = Field(
        default="",
        description="A short, exact, user-visible string copied verbatim from the source code that identifies this element (e.g. its title or label). Empty if none.",
    )


class ContentInventory(BaseModel):
    app_name: str = Field(default="", description="The product name visibly rendered in the app.")
    screens: list[str] = Field(default_factory=list, description="All navigable screens/views/tabs in the app.")
    items: list[InventoryItem] = Field(
        default_factory=list,
        description="Every meaningful user-visible section and component (KPI cards, charts, tables, lists, banners, forms, nav items, brand mark, etc.).",
    )


class DeltaPlan(BaseModel):
    feature_summary: str = Field(description="High-level description of the new capability or structural change.")
    architectural_notes: list[str] = Field(
        default_factory=list,
        description="Key decisions on state management, component tree, and Tailwind patterns."
    )
    new_features: list[str] = Field(
        default_factory=list,
        description="List of specific sub-features to implement."
    )
    new_pages: list[str] = Field(
        default_factory=list,
        description="Any new views or sub-screens to introduce."
    )
    affected_files: list[str] = Field(
        description="Specific list of files in the project to create or modify."
    )
    preserved_invariants: list[str] = Field(
        description="Existing project invariants that must remain 100% untouched (app_name, custom SVG brand emblem, unaffected components)."
    )
    theme_decision: str = Field(
        default="preserve",
        description="Theme reasoning decision: 'preserve' (keep current theme as-is), 'replace_with_light' (user asked to switch/change to light theme), 'replace_with_dark' (user asked to switch/change to dark theme), or 'add_toggle_keep_both' (user asked to add an in-app toggle so both themes can be switched interactively)."
    )
    theme_reasoning: str = Field(
        default="",
        description="Detailed rationale on the user's theme intent and how it affects the project."
    )
    new_palette_theme: str | None = Field(
        default=None,
        description="Updated palette theme description if theme was replaced (e.g. 'Clean Modern Light')."
    )
    should_create_logo: bool = Field(
        default=False,
        description="Whether to generate a new brand logo image. False by default for follow-ups unless the user explicitly requested a new or redesigned logo."
    )
    logo_prompt: str | None = Field(
        default=None,
        description="Prompt for image generator if the user explicitly requested a new logo."
    )


class BrandDesignSpec(BaseModel):
    app_name: str = Field(
        description="Brand name for the application. Use the provided name if given, or invent a creative, relevant one."
    )
    domain_description: str = Field(
        description="Concise description of the product purpose."
    )
    visual_metaphor: str = Field(
        description="The core visual concept for the logo — what it represents and why. This is your creative interpretation of the brand."
    )
    archetype: str = Field(
        default="auto",
        description="The mathematical geometric emblem archetype: 'apex_pulse' (growth/analytics), 'iso_cube' (data/infra), 'orbital_infinity' (workflows/saas), 'quantum_nexus' (ai/devtools), 'prism_spectrum' (creative/media), 'shield_vault' (security/compliance), 'vortex_turbine' (speed/engine), or 'monogram_crest' (bold lettermark)."
    )
    primary_color: str = Field(
        default="",
        description="Primary brand hex color for the emblem (e.g. '#10B981', '#6366F1', '#F59E0B', '#06B6D4')."
    )
    secondary_color: str = Field(
        default="",
        description="Secondary brand hex color for the emblem gradient (e.g. '#06B6D4', '#3B82F6', '#EC4899')."
    )
    accent_colors: str = Field(
        default="",
        description="Color palette for the logo, informed by the app's theme."
    )
    icon_prompt: str = Field(
        default="",
        description="Detailed prompt describing the logo to generate as an SVG icon. Include visual details, composition, colors, and style."
    )
    style_rationale: str = Field(
        default="",
        description="Brief explanation of why you chose this particular style for this brand."
    )


class Task(BaseModel):
    id: str
    agent: AgentRole
    title: str
    description: str

    depends_on: list[str] = Field(
        default_factory=list,
        description="Task IDs that must conceptually be considered before this task.",
    )


class Plan(BaseModel):
    reasoning: str
    should_create_logo: bool = Field(
        default=True,
        description="Whether to generate a bespoke brand logo image. True by default for initial/fresh UI generation. Set to False ONLY if user specifically requests no logo (e.g. text-only branding, no logo)."
    )
    logo_prompt: str | None = Field(
        default=None,
        description="Detailed prompt for the image generator describing the bespoke brand mark (modern minimalist app icon, tech geometry, isolated, vibrant gradient matching domain)."
    )
    tasks: list[Task]


class AgentOutput(BaseModel):
    summary: str

    findings: list[str] = Field(
        default_factory=list
    )

    decisions: list[str] = Field(
        default_factory=list
    )

    open_questions: list[str] = Field(
        default_factory=list
    )


class WorkerResult(TypedDict):
    task_id: str
    agent: AgentRole
    title: str

    summary: str
    findings: list[str]
    decisions: list[str]
    open_questions: list[str]


class MVPPageSpec(BaseModel):
    id: str = Field(description="Short snake_case slug, e.g. 'dashboard', 'catalog', 'my_courses', 'course_player', 'quizzes', 'settings', 'login'.")
    path: str = Field(description="Exact react-router-dom path, e.g. '/', '/catalog', '/courses', '/courses/:id', '/quizzes', '/settings', '/login'.")
    nav_label: str | None = Field(
        default=None,
        description="Sidebar/navbar link label for top-level navigable pages (e.g. 'Dashboard', 'All Courses', 'My Courses', 'Quizzes', 'Settings'). Set null for nested detail routes ('/courses/:id') or full-screen auth ('/login')."
    )
    file_path: str = Field(description="Exact TSX page file path, e.g. 'src/pages/Dashboard.tsx', 'src/pages/Catalog.tsx'.")
    component_name: str = Field(description="PascalCase React component name, e.g. 'Dashboard', 'Catalog', 'CoursePlayer'.")
    uses_layout: bool = Field(
        default=True,
        description="True for workspace pages rendered inside the shared <Layout /> <Outlet /> shell; False for full-screen standalone routes like '/login'."
    )
    purpose: str = Field(description="One concise sentence explaining what the user accomplishes on this page.")
    required_sections: list[str] = Field(
        default_factory=list,
        description="Concrete UI sections/widgets that MUST be rendered on this page (e.g. ['Hero welcome banner + weekly study Recharts spline', '4 KPI metric cards', 'Continue Learning cards with progress bars'])."
    )
    interactive_flows: list[str] = Field(
        default_factory=list,
        description="Concrete user interactions and state mutations on this page (e.g. ['Filter courses by category/level', 'Click Enroll to add course to My Courses', 'Click card to navigate to /courses/:id'])."
    )


class ProjectBlueprint(BaseModel):
    app_name: str = Field(
        default="",
        description="An original, domain-grounded name for the product/application tailored to the user's request. NEVER use 'ForgeUI'."
    )

    layout_strategy: str = Field(
        default="",
        description="Free-form design brief written for THIS product: the navigation model, page/section structure, information density, visual personality, and motion tone that best serve the user's request, reasoned from the request itself (not picked from a fixed category)."
    )

    visual_metaphor: str = Field(
        default="",
        description="Leave EMPTY STRING ('') by default! Populate ONLY if the user explicitly requested a decorative character, mascot, ambient scene, or animated illustration (e.g. 'swimming dolphin', 'floating rocket'). NEVER invent one for standard apps or dashboards."
    )

    mvp_pages: list[MVPPageSpec] = Field(
        default_factory=list,
        description="Complete, exhaustive executable list of EVERY MVP page in this product. Every sidebar/navbar link in the app MUST correspond 1:1 to a real entry here (ZERO dead links). For multi-page web apps (LMS, SaaS, CRM, e-commerce), enumerate all essential end-to-end screens (typically 5-8 pages including Home/Dashboard, All-Items Catalog/Browse, User Collection/My Items, Nested Detail Workspace '/items/:id', secondary core modules, Settings, and Login when account-based). For marketing/landing pages, keep 1-3 focused pages."
    )

    sections_spec: list[str] = Field(
        default_factory=list,
        description="Section-by-section or view-by-view specification detailing headings, domain content depth, interactive controls/states, and visual/motion treatment tailored to the product."
    )

    user_flows: list[str] = Field(
        default_factory=list,
        description="Core end-to-end user journeys & nested navigation flows (e.g. Discover/Browse -> Create/Enroll -> Collection List with progress -> Click Item -> Nested Detail Workspace -> State Mutation, plus Sign Out -> Login/Sign-Up for account-based apps). Empty only for stateless single-view utilities."
    )

    palette_theme: str = Field(
        default="Modern Dark",
        description="Color palette and theme mode for this specific product, with concrete hex values for background, surface, text, primary, and accent. Derived from the user's stated preference, any reference image, or the product's personality — not from a fixed preset list."
    )

    logo_concept: str = Field(
        default="",
        description="Leave empty ('') unless the user explicitly requested a specific logo design, symbol, or motif in their prompt. NEVER invent a logo description or visual metaphor when the user did not specify one."
    )

    logo_url: str | None = Field(
        default=None,
        description="Public or signed CDN URL of the bespoke brand logo image asset. Rendered in Header and Sidebar via <img src={logo_url} />."
    )

    product_summary: str

    target_users: list[str]

    pages: list[str] = Field(
        description="Every screen in the product journey. Use as many as the product needs. If the user names a count or a screen list, follow that exactly. Each entry is its own view."
    )

    routes: list[dict[str, str]] = Field(
        default_factory=list,
        description="Application navigation routes as per the generated UI matching the pages (e.g. [{'path': '/', 'label': 'Overview'}, {'path': '/courses', 'label': 'Courses'}, {'path': '/quiz', 'label': 'Quiz Dashboard'}])."
    )

    core_features: list[str]

    design_direction: list[str]

    technical_notes: list[str]

    unresolved_questions: list[str]


MotionPattern = Literal[
    "morphing_pill_nav",
    "pinned_hero_expand",
    "scrubbed_text_reveal",
    "angled_card_fan",
    "pinned_orbital_showcase",
    "horizontal_scroll_track",
    "sticky_split_narrative",
    "parallax_float_layer",
    "stagger_scale_grid",
    "surface_contrast_shift",
]


class MotionStageSpec(BaseModel):
    """Structured per-section scroll choreography contract within MotionIR."""
    order: int = Field(description="1-based vertical order of this stage down the page.")
    section_name: str = Field(description="Human-readable section role (e.g. 'Navigation', 'Hero', 'Manifesto', 'Showcase', 'Process').")
    pattern: MotionPattern = Field(description="Canonical composable motion primitive matching the observed choreography.")
    runway_vh: int = Field(
        default=180,
        description="Vertical scroll runway height in viewport units (e.g. 220 for pinned hero, 260 for orbital showcase, 100 for non-pinned)."
    )
    scrub: float = Field(
        default=0.8,
        description="GSAP ScrollTrigger scrub smoothing in seconds (0.5 - 1.2 for silky momentum)."
    )
    surface_theme: Literal["dark", "light", "accent"] = Field(
        default="dark",
        description="Dominant background tone for this section so dark/light alternating bands are preserved."
    )
    motion_mechanics: str = Field(
        description="Exact observed transform/opacity behavior (e.g. 'Hero preview card expands from scale(0.84) to 1.0 with rounded-3xl -> rounded-xl while floating metric chips drift upward with parallax')."
    )
    primitive_component: str = Field(
        description="Target component from '@/lib/motion-primitives' (e.g. 'MorphingPillNav', 'PinnedHeroStage', 'ScrubbedTextReveal', 'AngledCardFan', 'PinnedOrbitalShowcase', 'HorizontalScrollTrack', 'StickySplitNarrative', 'ParallaxLayer', 'StaggerScaleGrid')."
    )
    params: dict[str, Any] = Field(
        default_factory=dict,
        description="Optional numeric/style hints for the primitive (e.g. {'initialScale': 0.85, 'tiltDegrees': 12, 'steps': 4})."
    )


class MotionIR(BaseModel):
    """
    Canonical Motion Intermediate Representation (Motion IR) bridging reference URL
    inspection -> composable code generation -> deterministic Playwright verification.
    """
    source_domain: str = Field(default="", description="Reference domain inspected (e.g. 'www.outcrowd.io').")
    inspection_mode: Literal["dense_scanner", "pro_react_browser", "prompt_inferred"] = Field(
        default="dense_scanner",
        description="Which observation engine produced this MotionIR."
    )
    has_scroll_choreography: bool = Field(
        default=True,
        description="True when meaningful scroll-linked choreography (pinning, scrubbing, parallax, nav morphing) should be engineered."
    )
    smooth_scroll: bool = Field(
        default=True,
        description="Whether to wrap the page in <SmoothScrollProvider> (Lenis synced to GSAP ScrollTrigger)."
    )
    lenis_lerp: float = Field(
        default=0.09,
        description="Lenis inertia smoothing factor (0.07 - 0.12)."
    )
    estimated_page_runway_vh: int = Field(
        default=650,
        description="Recommended total vertical scroll height in vh across all stages."
    )
    detected_libraries: list[str] = Field(
        default_factory=list,
        description="Motion libraries observed on reference (e.g. ['GSAP / ScrollTrigger', 'Lenis Smooth Scroll'])."
    )
    choreography_summary: str = Field(
        default="",
        description="2-3 sentence art-director brief describing the overall pacing, alternating dark/light rhythm, and scroll feel."
    )
    stages: list[MotionStageSpec] = Field(
        default_factory=list,
        description="Ordered list of scroll-choreographed stages to implement and verify."
    )


class ForgeState(TypedDict, total=False):
    mode: Literal["plan", "build"]
    code_artifact: dict
    user_approval: dict
    react_code: str              # Backward compat: main App.tsx content (populated from generated_files)
    generated_files: dict        # NEW: full multi-file map {"src/App.tsx": "...", ...}
    generated_dependencies: dict # NEW: extra deps beyond base template {"recharts": "^2.12.0"}
    routes: list[dict[str, str]] # Dynamic navigation routes as per generated UI
    screenshot_path: str         # Path to the local saved screenshot
    screenshot_url: str          # Supabase storage signed URL
    critique: dict               # The CriticEvaluation output
    previous_critique: dict      # Previous iteration's critique (for loop detection)
    repair_attempts: int         # Combined legacy loop counter
    syntax_attempts: int         # Dedicated syntax/compile fixer counter (independent from visual repairs)
    visual_attempts: int         # Dedicated visual refiner counter (never starved by syntax fixes)
    repair_snapshot: dict | None # Files from before the current repair loop
    summary: dict                # The SummaryOutput (message and suggestions)
    attached_files: list[str]
    attached_images: list[dict]  # list of {"filename": str, "b64": str, "mime_type": str}
    render_error: str | None     # Render/compilation error from the sandbox
    visual_evidence: dict | None # Multi-screenshot audit from BrowserAgent
    static_audit: dict | None    # Layer 1 esbuild + MVP coverage + dead-link audit

    messages: Annotated[
        list[AnyMessage],
        add_messages,
    ]

    project_id: str
    user_request: str

    sanitized_request: str
    blocked_reason: str | None

    plan: list[dict]

    worker_results: Annotated[
        list[WorkerResult],
        operator.add,
    ]

    blueprint: dict
    scope: ScopeType
    affected_files: list[str]
    delta_plan: dict
    change_request: dict | None
    change_impact: dict | None
    preservation_contract: dict | None
    change_strategy: dict | None
    escalated_strategy: str | None
    verification_contract: dict | None
    preferred_theme: str | None
    include_theme_toggle: bool | None
    logo_url: str | None
    previous_logo_url: str | None
    should_create_logo: bool | None
    generated_assets: list[dict] | None
    routes: list[dict] | None
    usage_stats: dict | None
    last_completed_stage: str | None
    failed_node: str | None

    design_fork_type: str | None
    selected_design_archetype: str | None
    selected_design_palette: str | None
    selected_design_primary: str | None
    selected_design_secondary: str | None
    selected_design_accent: str | None
    design_fork_metadata: dict | None

    clarifications: list[dict]
    clarification_data: dict | None
    clarified_intent: str | None
    image_intent: str | None
    image_intent_reasoning: str | None
    reference_visual_language: str | None
    motion_ir: dict | None
    url_reference_warnings: list[str] | None

    # Context for regression-safe follow-ups
    baseline_screenshot: dict | None          # Screenshot of the version before this turn ({"b64", "mime_type"})
    content_inventory: dict | None            # LLM-extracted inventory of user-visible content that must survive
    version_history: list[dict] | None        # Recent versions: [{"version", "user_prompt", "generated_files", "blueprint"}]
    restore_version: int | None
    restore_mode: str | None

    status: Annotated[
        Literal[
            "received",
            "clarifying",
            "awaiting_input",
            "planning",
            "working",
            "synthesizing",
            "blocked",
            "completed",
            "failed",
            "code_generated",
            "rendering",
            "critiquing",
            "repairing",
            "rate_limited",
        ],
        take_last,
    ]

class WorkerState(TypedDict, total=False):
    user_request: str
    task: dict
    project_id: str
    attached_images: list[dict]
    attached_files: list[str]


@dataclass
class ProjectContext:
    project_id: str


