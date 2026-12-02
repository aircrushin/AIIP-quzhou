import { handleStudioEdge } from "./proxy.ts";

export default {
  async fetch(request, env): Promise<Response> {
    return handleStudioEdge(request, env);
  },
} satisfies ExportedHandler<Env>;
