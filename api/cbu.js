const cbuFunction = require("../netlify/functions/cbu");

module.exports = async function cbuApi(request, response) {
  try {
    const url = new URL(request.url, "http://localhost");
    const queryStringParameters = Object.fromEntries(url.searchParams.entries());
    const result = await cbuFunction.handler({ queryStringParameters });

    for (const [name, value] of Object.entries(result.headers || {})) {
      response.setHeader(name, value);
    }
    response.status(result.statusCode || 200).send(result.body || "");
  } catch (error) {
    response.status(500).json({ detail: error.message || "Server xatosi" });
  }
};
