// Copyright © 2026 AiSSAY, Inc. All rights reserved.
// Use is governed by the LICENSE file that ships with this copy.
//
// opencode.js: Trial Plate in OpenCode, and in Kilo Code, which is built on it. It shows them where the skill is, and does nothing else.
import { fileURLToPath } from "node:url";

const SKILLS = fileURLToPath(new URL("../skills", import.meta.url));

export const TrialPlate = async () => ({
  config: async (config) => {
    config.skills ??= {};
    config.skills.paths ??= [];
    if (!config.skills.paths.includes(SKILLS)) config.skills.paths.push(SKILLS);
  },
});

export default TrialPlate;
