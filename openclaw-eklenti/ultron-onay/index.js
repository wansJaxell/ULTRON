// ULTRON sesli onay geçidi: tarayıcı ve masaüstü eylemlerini Patron'un sesli onayına bağlar.
// Onay istekleri gateway'den plugin.approval.requested olarak ULTRON'a gelir; ULTRON sesli sorar.
import { decide } from "./kurallar.js";

export default {
  id: "ultron-onay",
  name: "ULTRON Sesli Onay",
  description: "Tarayıcı ve masaüstü eylemlerinden önce Patron'un sesli onayını ister.",
  register(api) {
    api.on("before_tool_call", async (event) => {
      const verdict = decide(event.toolName, event.params);
      if (verdict.action === "block") {
        return { block: true, blockReason: verdict.reason };
      }
      if (verdict.action === "ask") {
        return {
          requireApproval: {
            title: verdict.title,
            description: verdict.description,
            severity: "warning",
            allowedDecisions: ["allow-once", "deny"],
            timeoutMs: 120_000,
            timeoutReason: "Patron onay vermedi; eylem yapılmadı.",
          },
        };
      }
      return undefined;
    });
  },
};
