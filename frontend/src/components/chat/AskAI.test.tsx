import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: { ...actual.api, chatSession: vi.fn(), chatSuggestions: vi.fn(), chatQuery: vi.fn(), chatClearSession: vi.fn() },
  };
});

import { api } from "@/lib/api";
import { AskAI } from "./AskAI";

describe("AskAI", () => {
  beforeEach(() => {
    (api.chatSuggestions as unknown as ReturnType<typeof vi.fn>).mockResolvedValue({ suggestions: ["How financially healthy are we?"] });
  });

  test("opens the assistant in a drawer and keeps it after closing", async () => {
    render(<AskAI datasetId="ds-1" datasetName="real_estate.csv" analysisMode="self_analysis" />);
    expect(screen.queryByRole("dialog", { name: "Ask AI" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Ask AI/ }));
    const drawer = screen.getByRole("dialog", { name: "Ask AI" });
    expect(drawer).toBeInTheDocument();
    expect(await screen.findByText("How financially healthy are we?")).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "Escape" });
    // Still mounted (conversation kept) but hidden.
    expect(screen.getByRole("dialog", { name: "Ask AI", hidden: true }).closest("[aria-hidden]")).toHaveAttribute("aria-hidden", "true");
  });
});
