import { vi } from "vitest";

/**
 * Stand-in for `next/navigation` in component tests:
 * `vi.mock("next/navigation", () => import("@/test/next-navigation"))`.
 */
export const router = {
  push: vi.fn(),
  replace: vi.fn(),
  refresh: vi.fn(),
  back: vi.fn(),
  prefetch: vi.fn(),
};
export const navigation = { pathname: "/", search: new URLSearchParams() };

export const useRouter = () => router;
export const usePathname = () => navigation.pathname;
export const useSearchParams = () => navigation.search;
export const useParams = () => ({});
export const redirect = vi.fn();
export const notFound = vi.fn();
