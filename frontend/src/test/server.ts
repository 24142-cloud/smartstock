import { setupServer } from "msw/node";

/**
 * MSW server shared by every component test. Tests add their own handlers with
 * `server.use(...)`; any request without a handler fails the test.
 */
export const server = setupServer();
