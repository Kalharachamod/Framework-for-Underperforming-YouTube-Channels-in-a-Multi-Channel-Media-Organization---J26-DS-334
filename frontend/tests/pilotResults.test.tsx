import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect,it } from "vitest";
import userEvent from "@testing-library/user-event";
import { Component2Page } from "../src/features/component_2/Component2Page";
it("opens the pilot and compares the original model", async () => {
  render(<MemoryRouter initialEntries={["/component-2"]}><Component2Page /></MemoryRouter>);
  await userEvent.click(screen.getByText(/Latest experiment results/));
  expect(screen.getByText("157 / 300")).toBeVisible();
  await userEvent.click(screen.getByRole("button",{name:"Micro-F1"}));
  await userEvent.click(screen.getByRole("button",{name:/Original 0.612/}));
  expect(screen.getByText("169 / 300")).toBeVisible();
});
