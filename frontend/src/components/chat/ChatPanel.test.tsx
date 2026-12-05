/** C11: a failed or aborted history fetch must not wipe the user's chat. */
import { render, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: { ...actual.api, chatSession: vi.fn(), chatSuggestions: vi.fn(), chatQuery: vi.fn(), chatClearSession: vi.fn() },
  };
});

import { api, ApiError } from "@/lib/api";
import { ChatPanel } from "./ChatPanel";

const KEY = "chat.session.self_analysis.ds-1.-.-";
const mockSession = api.chatSession as unknown as ReturnType<typeof vi.fn>;

describe("ChatPanel session persistence", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.localStorage.clear();
    (api.chatSuggestions as unknown as ReturnType<typeof vi.fn>).mockResolvedValue({ suggestions: [] });
    window.localStorage.setItem(KEY, "session-123");
  });

  test("keeps the session when the history request fails for a transient reason", async () => {
    mockSession.mockRejectedValue(new ApiError("Network request failed", 0, "NETWORK_ERROR"));
    render(<ChatPanel datasetId="ds-1" analysisMode="self_analysis" />);
    await waitFor(() => expect(mockSession).toHaveBeenCalled());
    await new Promise((r) => setTimeout(r, 20));
    expect(window.localStorage.getItem(KEY)).toBe("session-123");
  });

  test("keeps the session when the request is aborted by unmounting", async () => {
    mockSession.mockImplementation(
      (_id: string, signal: AbortSignal) =>
        new Promise((_res, rej) => signal.addEventListener("abort", () => rej(new DOMException("aborted", "AbortError")))),
    );
    const { unmount } = render(<ChatPanel datasetId="ds-1" analysisMode="self_analysis" />);
    await waitFor(() => expect(mockSession).toHaveBeenCalled());
    unmount();
    await new Promise((r) => setTimeout(r, 20));
    expect(window.localStorage.getItem(KEY)).toBe("session-123");
  });

  test("forgets the session only when the server says it no longer exists", async () => {
    mockSession.mockRejectedValue(new ApiError("Chat session not found", 404, "HTTP_ERROR"));
    render(<ChatPanel datasetId="ds-1" analysisMode="self_analysis" />);
    await waitFor(() => expect(window.localStorage.getItem(KEY)).toBeNull());
  });
});
