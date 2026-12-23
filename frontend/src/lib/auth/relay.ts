import { NextResponse } from "next/server";

import { BACKEND_DOWN } from "./django";

/** Headers of a Django response the browser needs (body type, downloads, rate limits). */
const RELAYED_HEADERS = ["content-type", "content-disposition", "retry-after"];

/** Copies a Django response (status, body, relayed headers) into a Next.js response. */
export async function relay(response: Response): Promise<NextResponse> {
  const headers = new Headers();
  for (const name of RELAYED_HEADERS) {
    const value = response.headers.get(name);
    if (value) headers.set(name, value);
  }
  const empty = response.status === 204 || response.status === 304;
  return new NextResponse(empty ? null : await response.arrayBuffer(), {
    status: response.status,
    headers,
  });
}

/** 503 in the standard error format when Django cannot be reached. */
export function backendDown(): NextResponse {
  return NextResponse.json(BACKEND_DOWN, { status: 503 });
}
