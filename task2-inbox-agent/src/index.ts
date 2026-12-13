import { getConfig } from "./config.ts";
import { createInboxServer } from "./server.ts";

const config = getConfig();
const { server } = createInboxServer(config, true);

server.listen(config.port, config.host, () => {
  console.log(`Task 2 Inbox Agent (TypeScript) listening at http://${config.host}:${config.port}`);
});
