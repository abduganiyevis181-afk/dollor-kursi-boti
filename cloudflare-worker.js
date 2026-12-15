export default {
  async fetch(request, env) {
    const requestUrl = new URL(request.url);

    const isBackendRoute =
      requestUrl.pathname.startsWith("/api/") || requestUrl.pathname === "/admin";
    if (!isBackendRoute) {
      return env.ASSETS.fetch(request);
    }

    if (!env.API_ORIGIN) {
      return Response.json(
        { detail: "Set API_ORIGIN in wrangler.jsonc to enable backend routes." },
        { status: 503 },
      );
    }

    const apiUrl = new URL(
      `${requestUrl.pathname}${requestUrl.search}`,
      env.API_ORIGIN,
    );
    return fetch(new Request(apiUrl, request));
  },
};
