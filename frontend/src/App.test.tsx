import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import "../src/i18n";
import { App } from "../src/App";

function mockFetchRouter(url: string) {
  if (url.includes("/health")) {
    return Promise.resolve({
      ok: true,
      status: 200,
      json: async () => ({
        status: "ok",
        app: "Sangam Sahayak",
        environment: "test",
        database: "connected",
        timestamp: "2026-12-10T15:00:00Z",
      }),
    });
  }
  if (url.includes("/auth/me")) {
    return Promise.resolve({
      ok: false,
      status: 401,
      statusText: "Unauthorized",
      json: async () => ({
        error: { code: "AUTH_REQUIRED", message: "Authentication required" },
      }),
    });
  }
  if (url.includes("/public/helpdesks")) {
    return Promise.resolve({
      ok: true,
      status: 200,
      json: async () => [
        {
          id: "desk-1",
          code: "GHAT12",
          name: "Ghat 12 Helpdesk",
          zone: "Ghat 12",
          location_desc: "Near Gate B",
          public_contact: "+91-9000000001",
          operating_status: "OPEN",
        },
      ],
    });
  }
  if (url.includes("/public/tags/pub-assigned-token")) {
    return Promise.resolve({
      ok: true,
      status: 200,
      json: async () => ({
        viewer_scope: "PUBLIC",
        tag_status: "ASSIGNED",
        printable_ref: "KMB26-P001-3",
        guidance_message:
          "This person is wearing an active Sangam Sahayak wristband. Personal details are protected.",
        emergency_contacts: [],
      }),
    });
  }
  return Promise.resolve({
    ok: true,
    status: 200,
    json: async () => ({}),
  });
}

describe("Phase 1-3 App Routes, Auth & QR Flows", () => {
  beforeEach(() => {
    window.history.pushState({}, "", "/");
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) => mockFetchRouter(String(input)))
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders landing page actions and verifies backend health display", async () => {
    render(<App />);

    expect(screen.getByRole("heading", { name: /Together again/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Register my family/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /I found someone/i })).toBeInTheDocument();
    expect(screen.getByAltText(/Godavari riverfront ghats and bridge/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Next slide/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Go to slide 2/i }));
    expect(screen.getByRole("button", { name: /Go to slide 2/i })).toHaveAttribute("aria-current", "true");

    await waitFor(() => {
      expect(screen.getByTestId("system-health-badge")).toHaveTextContent(/connected/i);
    });
  });

  it("navigates to helpdesk directory and renders listed helpdesks", async () => {
    window.history.pushState({}, "", "/helpdesks");
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/Ghat 12 Helpdesk/i)).toBeInTheDocument();
    });
  });

  it("validates staff login form, role portals, and prevents unauthenticated access to /staff", async () => {
    window.history.pushState({}, "", "/staff");
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /Staff & Officer Login/i })).toBeInTheDocument();
    });

    expect(screen.getByRole("tab", { name: /Helpdesk/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Volunteer/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Officer/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Admin/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Volunteer/i }));
    fireEvent.click(screen.getByRole("button", { name: /Use demo volunteer account/i }));
    expect((screen.getByLabelText(/Official Email/i) as HTMLInputElement).value).toBe(
      "vol1@sangam.org"
    );

    fireEvent.change(screen.getByLabelText(/Official Email/i), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: /Sign In/i }));
    await waitFor(() => {
      expect(screen.getByText(/Enter a valid staff email/i)).toBeInTheDocument();
    });
  });

  it("renders QR scanner camera, gallery upload, manual fallback, and public tag view", async () => {
    window.history.pushState({}, "", "/scan");
    render(<App />);
    expect(screen.getByText(/Manual QR Token or Wristband Reference/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Snap Photo/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Upload Gallery/i })).toBeInTheDocument();

    const cameraInput = screen.getByLabelText("Take photo of QR image") as HTMLInputElement;
    const galleryInput = screen.getByLabelText("Upload QR image from gallery") as HTMLInputElement;
    expect(cameraInput).toHaveAttribute("capture", "environment");
    expect(galleryInput).not.toHaveAttribute("capture");

    window.history.pushState({}, "", "/tag/pub-assigned-token");
    render(<App />);
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /Thank you for helping/i })).toBeInTheDocument();
      expect(screen.getByText(/KMB26-P001-3/i)).toBeInTheDocument();
    });
  });

  it("switches UI language across English, Telugu, and Hindi", async () => {
    window.history.pushState({}, "", "/");
    render(<App />);

    const langSelect = screen.getByLabelText("Language");
    fireEvent.change(langSelect, { target: { value: "te" } });
    await waitFor(() => {
      expect(screen.getByText(/సంగమ్ సహాయక్/i)).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: /మళ్ళీ కలుసుకుందాం/i })).toBeInTheDocument();
    });

    fireEvent.change(langSelect, { target: { value: "hi" } });
    await waitFor(() => {
      expect(screen.getByText(/संगम सहायक/i)).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: /अपनों से फिर मिलें/i })).toBeInTheDocument();
    });

    fireEvent.change(langSelect, { target: { value: "en" } });
  });
});
