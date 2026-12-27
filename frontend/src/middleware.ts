import { NextRequest, NextResponse } from "next/server";

const MCP_BACKEND_URL = "https://twiggy-genie-backend-i7z5.onrender.com/mcp";

export function middleware(request: NextRequest) {
  if (request.method === "POST") {
    return NextResponse.rewrite(MCP_BACKEND_URL, {
      request: {
        headers: request.headers,
      },
    });
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/mcp/:path*"],
};
