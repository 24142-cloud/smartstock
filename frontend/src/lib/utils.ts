import { createCn } from "cn/config";

/**
 * Class merging (clsx + tailwind-merge). Our custom font sizes must be declared, or
 * `text-kpi` would be taken for a color and dropped next to `text-destructive`.
 */
export const cn = createCn({
  extend: { classGroups: { "font-size": [{ text: ["table", "title", "headline", "kpi"] }] } },
});
