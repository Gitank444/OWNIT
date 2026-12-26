// Screens added after the first journey.
const interview = async (p, home, wait, start) => {
  await p.goto(`${home}/interview`);
  await p.getByRole("button", { name: start }).click();
  await p.getByRole("textbox").fill("It answers questions about campus documents. It has several endpoints and uses vector search.");
  await wait(p);
};
export const more = ({ home, wait }) => ({
  learn: async (p) => { await p.goto(`${home}/learn?concept=langgraph`); await wait(p); },
  "learn-low": async (p) => { await p.goto(`${home}/learn?concept=vector_search`); await p.getByRole("button", { name: "Show the points" }).first().click(); await wait(p); },
  report: async (p) => { await p.goto(`${home}/report`); await wait(p); },
  "report-low": async (p) => { await p.goto(`${home}/report`); await p.getByRole("heading", { name: "Choices you may have to defend" }).scrollIntoViewIfNeeded(); await wait(p); },
  "interview-start": async (p) => { await p.goto(`${home}/interview`); await wait(p); },
  "interview-check": async (p) => { await interview(p, home, wait, /^Start (the interview|a new one)/); await p.getByRole("button", { name: /strong answer contains/ }).click(); await wait(p); },
  "ai-interview": async (p) => {
    await p.goto(`${home}/map`);
    await p.goto(`${home}/interview`); await wait(p);
    const allow = p.getByRole("button", { name: "Allow for this project" });
    if (await allow.isVisible()) await allow.click();
    await interview(p, home, wait, "Start with AI feedback"); await p.getByRole("button", { name: "Get AI feedback" }).click(); await p.getByText("AI explanation").waitFor(); await wait(p);
  },
  "ai-traces": async (p) => { await p.goto(`${home.split("#")[0]}#/traces`); await wait(p); },
});
