import { betterAuth } from "better-auth";

import { authOptions } from "./auth_options.js";

export const auth = betterAuth(authOptions);
