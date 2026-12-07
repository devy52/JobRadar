import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { JobRadarRoutes } from "./App";
import { UsagePage } from "./pages/UsagePage";

function renderWithProviders(ui: React.ReactElement, initialRoute = "/") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[initialRoute]}>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("JobRadar frontend", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders local Sign-In / Create Account screen when unauthenticated", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Authentication required." }), { status: 401 }),
    );
    renderWithProviders(<JobRadarRoutes />);
    expect(await screen.findByRole("button", { name: /Create Account/i })).toBeInTheDocument();
  });

  it("renders 4-tab NothingOS shell, LinkedIn filters, clickable job cards, and full-action drawer", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof Request ? input.url : "";
      if (url.includes("/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u1",
            email: "alice@example.com",
            display_name: "Alice Sharma",
            avatar_url: null,
            created_at: "2026-12-07T00:00:00Z",
          }),
          { status: 200 },
        );
      }
      if (url.includes("/alerts/inbox")) {
        return new Response(JSON.stringify({ unread_count: 2, items: [] }), { status: 200 });
      }
      if (url.includes("/profiles/active")) {
        return new Response(JSON.stringify({ detail: "No active profile" }), { status: 404 });
      }
      if (url.includes("/presets")) {
        return new Response(JSON.stringify({ items: [] }), { status: 200 });
      }
      if (url.includes("/jobs")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "j1",
                canonical_url: "https://example.com/jobs/backend-1",
                source_urls: [{ provider: "remotive", url: "https://example.com/jobs/backend-1" }],
                company: "Acme Cloud",
                title: "Backend Python Engineer",
                domain_category: "tech",
                location: "Remote",
                country: "GLOBAL",
                state_region: "",
                city: "",
                work_mode: "remote",
                salary_min: null,
                salary_max: null,
                salary_currency: "INR",
                employment_type: "full_time",
                seniority: "junior",
                description_text: "Build FastAPI and PostgreSQL microservices cleanly.",
                is_agency: false,
                trust_score: 92,
                trust_flags: [],
                posted_at: "2026-12-07T00:00:00Z",
                last_seen_at: "2026-12-07T00:00:00Z",
                evaluation: {
                  id: "ev1",
                  verdict: "stretch",
                  gate_failed_at: null,
                  relevance_score: 74,
                  ats_score: 78,
                  matched_terms: ["Python", "FastAPI"],
                  missing_requirements: [],
                  dealbreakers: [],
                  evaluated_at: "2026-12-07T00:00:00Z",
                },
              },
            ],
            total: 1,
            page: 1,
            page_size: 20,
            has_more: false,
            counts_by_verdict: { strong_match: 0, stretch: 1, reject: 0, unevaluated: 0 },
          }),
          { status: 200 },
        );
      }
      return new Response("{}", { status: 200 });
    });

    renderWithProviders(<JobRadarRoutes />, "/jobs");
    expect(await screen.findByText(/Switch Account/i)).toBeInTheDocument();
    expect(screen.getByText("alice@example.com")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Jobs$/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Profile$/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Tracker/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^System$/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Scan & Match Jobs/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/Date Posted/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Experience Level/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Job Type/i)).toBeInTheDocument();

    // Multi-select work mode pills can be active together
    const hybridPill = screen.getByRole("button", { name: /^Hybrid$/i });
    const remotePill = screen.getByRole("button", { name: /^Remote$/i });
    fireEvent.click(hybridPill);
    fireEvent.click(remotePill);
    expect(hybridPill).toHaveAttribute("aria-pressed", "true");
    expect(remotePill).toHaveAttribute("aria-pressed", "true");

    // Clicking anywhere on the job card description opens the full-action detail drawer
    const cardSummary = await screen.findByText(/Build FastAPI and PostgreSQL microservices cleanly/i);
    fireEvent.click(cardSummary);

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toBeInTheDocument();
    expect(dialog).toHaveTextContent(/Estimate Salary \(Adzuna\)/i);
    expect(dialog).toHaveTextContent(/Save to Tracker/i);
    expect(dialog).toHaveTextContent(/Apply \(remotive\)/i);

    await waitFor(() => {
      expect(screen.getByText("2")).toBeInTheDocument();
    });
  });

  it("renders Adzuna 1,000/month quota metrics on UsagePage", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          generated_at: "2026-12-07T00:00:00Z",
          items: [
            {
              provider_name: "adzuna",
              display_name: "Adzuna",
              configured: true,
              live_calls_today: 4,
              live_calls_month: 25,
              cached_hits_month: 75,
              cache_hit_rate_pct: 75.0,
              monthly_quota: 1000,
              remaining_quota: 975,
              soft_warn_reached: false,
              hard_stop_reached: false,
              last_status_code: 200,
              last_error: null,
              last_called_at: "2026-12-07T00:00:00Z",
            },
          ],
        }),
        { status: 200 },
      ),
    );

    renderWithProviders(<UsagePage />);
    expect(await screen.findByText(/25 \/ 1000 calls/i)).toBeInTheDocument();
    expect(screen.getByText(/Remaining: 975/i)).toBeInTheDocument();
  });

  it("renders LinkedIn-style Profile sections, links, type-to-filter autocomplete, and country dropdown without Salary Currency", async () => {
    let resumeDeleted = false;
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof Request ? input.url : "";
      if (url.includes("/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u1",
            email: "aarav@example.com",
            display_name: "Aarav Sharma",
            avatar_url: null,
            created_at: "2026-12-07T00:00:00Z",
          }),
          { status: 200 },
        );
      }
      if (url.includes("/alerts/inbox")) {
        return new Response(JSON.stringify({ unread_count: 0, items: [] }), { status: 200 });
      }
      if (url.includes("/resumes/r1") && init?.method === "DELETE") {
        resumeDeleted = true;
        return new Response(null, { status: 204 });
      }
      if (url.includes("/resumes")) {
        return new Response(
          JSON.stringify({
            items: resumeDeleted
              ? []
              : [
                  {
                    id: "r1",
                    user_id: "u1",
                    label: "Student Resume",
                    filename: "aarav.pdf",
                    mime_type: "application/pdf",
                    is_active: true,
                    created_at: "2026-12-07T00:00:00Z",
                    word_count: 180,
                  },
                ],
          }),
          { status: 200 },
        );
      }
      if (url.includes("/profiles/active")) {
        if (resumeDeleted) {
          return new Response(JSON.stringify({ detail: "No active profile" }), { status: 404 });
        }
        return new Response(
          JSON.stringify({
            id: "p1",
            user_id: "u1",
            resume_id: "r1",
            updated_at: "2026-12-07T00:00:00Z",
            profile: {
              full_name: "Aarav Sharma",
              email: "aarav@example.com",
              phone: "+91 9876543210",
              current_location: "Hyderabad",
              target_titles: ["Backend Engineer"],
              suggested_titles: ["Backend Engineer", "Generative AI Engineer"],
              domains: ["tech"],
              total_years_experience: 0,
              seniority_tier: "junior",
              skills: ["Python", "FastAPI"],
              credentials: ["AWS Certified Cloud Practitioner"],
              education: ["B.Tech"],
              certifications_detailed: [
                {
                  name: "AWS Certified Cloud Practitioner",
                  issuing_organization: "Amazon Web Services",
                  issue_date: "2025",
                  expiration_date: "",
                  credential_id: "AWS-1",
                  credential_url: "https://aws.amazon.com/verify",
                },
              ],
              education_detailed: [
                {
                  school: "IIIT Hyderabad",
                  degree: "B.Tech",
                  field_of_study: "Computer Science",
                  start_year: "2022",
                  end_year: "2026",
                  grade: "8.9/10",
                },
              ],
              links: [
                { label: "GitHub", url: "https://github.com/aarav", needs_confirmation: true },
              ],
              languages: ["English", "Hindi"],
              locations: ["Hyderabad"],
              preferred_countries: ["IN"],
              work_modes: ["onsite"],
              employment_types: ["full_time"],
              expected_salary_min: 600000,
              salary_currency: "INR",
              notice_period: "Immediate",
              include_global_remote_feeds: true,
              sections_detected: ["summary", "skills", "education"],
              has_contact_email: true,
              has_contact_phone: true,
              summary_snippet: "Backend engineer",
            },
          }),
          { status: 200 },
        );
      }
      return new Response("{}", { status: 200 });
    });

    renderWithProviders(<JobRadarRoutes />, "/profile");
    expect(await screen.findByText(/01 \/\/ IDENTITY, CONTACT & LINKS/i)).toBeInTheDocument();
    expect(screen.getByText("IIIT Hyderabad")).toBeInTheDocument();
    expect(screen.getByText("AWS Certified Cloud Practitioner")).toBeInTheDocument();
    expect(screen.getByText("https://github.com/aarav")).toBeInTheDocument();
    expect(screen.queryByPlaceholderText(/Immediate \/ 30d/i)).not.toBeInTheDocument();

    // Flag country-code dropdown parses +91 and multi-select Work Modes allow >1 choice
    const countryCodeSelect = screen.getByLabelText(/Phone Country Code/i) as HTMLSelectElement;
    expect(countryCodeSelect.value).toBe("IN");
    expect(countryCodeSelect.options[0].textContent).toContain("+91");
    expect((screen.getByLabelText(/^Phone Number$/i) as HTMLInputElement).value).toBe(
      "9876543210",
    );
    const hybridBtn = screen.getByRole("button", { name: /^Hybrid$/i });
    fireEvent.click(hybridBtn);
    expect(screen.getByRole("button", { name: /Onsite/i })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: /Hybrid/i })).toHaveAttribute("aria-pressed", "true");

    // Focusing an empty autocomplete input MUST NOT open teacher defaults
    const titleInput = screen.getByLabelText(/Target Job Titles/i);
    fireEvent.focus(titleInput);
    expect(screen.queryByText(/PGT Hindi Teacher/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Software Engineer/i)).not.toBeInTheDocument();

    // Typing filters suggestions cleanly
    fireEvent.change(titleInput, { target: { value: "Soft" } });
    expect(await screen.findByText("Software Engineer")).toBeInTheDocument();

    // Suggested job titles from resume can be added in 1 click, and Re-parse is available
    expect(screen.getByRole("button", { name: /Re-parse resume Student Resume/i })).toBeInTheDocument();
    const suggestedBtn = await screen.findByRole("button", { name: /Generative AI Engineer/i });
    fireEvent.click(suggestedBtn);
    expect(screen.getByText("Generative AI Engineer")).toBeInTheDocument();

    // Auto-generated username link asks confirmation and clears on Confirm
    expect(await screen.findByText(/is this GitHub URL correct/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Confirm$/i }));
    expect(screen.queryByText(/is this GitHub URL correct/i)).not.toBeInTheDocument();

    // Advanced Settings reveals Preferred Countries dropdown and NO Salary Currency field
    fireEvent.click(screen.getByRole("button", { name: /ADVANCED SETTINGS/i }));
    expect(await screen.findByLabelText(/Preferred Countries/i)).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/Immediate \/ 30d/i)).toBeInTheDocument();
    expect(screen.queryByText(/Salary Currency/i)).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Save Profile & Sync Job Search/i }),
    ).toBeInTheDocument();

    // Deleting the active resume invokes DELETE and resets Profile cleanly
    const delBtn = screen.getByRole("button", { name: /Delete resume Student Resume/i });
    fireEvent.click(delBtn);
    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        "/api/v1/resumes/r1",
        expect.objectContaining({ method: "DELETE" }),
      );
      expect(screen.getByText(/NO ACTIVE PROFILE YET/i)).toBeInTheDocument();
    });
  });

  it("renders dynamic-height scrollable Kanban columns and plain-English Job Alerts", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof Request ? input.url : "";
      if (url.includes("/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u1",
            email: "alice@example.com",
            display_name: "Alice",
            avatar_url: null,
            created_at: "2026-12-07T00:00:00Z",
          }),
          { status: 200 },
        );
      }
      if (url.includes("/alerts/inbox")) {
        return new Response(JSON.stringify({ unread_count: 0, items: [] }), { status: 200 });
      }
      if (url.includes("/alerts/schedules")) {
        return new Response(JSON.stringify({ items: [] }), { status: 200 });
      }
      if (url.includes("/presets")) {
        return new Response(JSON.stringify({ items: [] }), { status: 200 });
      }
      if (url.includes("/applications")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "app1",
                user_id: "u1",
                canonical_job_id: "j1",
                evaluation_id: null,
                status: "saved",
                company: "Acme",
                title: "Python Developer",
                location: "Remote",
                canonical_url: "https://example.com/1",
                jd_snapshot_text: "",
                ats_score_snapshot: 85,
                notes: "",
                applied_at: null,
                updated_at: "2026-12-07T00:00:00Z",
              },
            ],
            counts_by_status: { saved: 1 },
          }),
          { status: 200 },
        );
      }
      return new Response("{}", { status: 200 });
    });

    renderWithProviders(<JobRadarRoutes />, "/tracker");
    const savedList = await screen.findByTestId("kanban-list-saved");
    expect(savedList.className).toContain("max-h-[540px]");
    expect(savedList.className).toContain("overflow-y-auto");

    fireEvent.click(screen.getByRole("button", { name: /Alerts & Schedules/i }));
    expect(await screen.findByLabelText(/Alert Frequency/i)).toBeInTheDocument();
    expect(screen.getByText(/Daily at 9:00 AM/i)).toBeInTheDocument();
    expect(screen.queryByPlaceholderText(/Optional Webhook URL/i)).not.toBeInTheDocument();
  });
});
