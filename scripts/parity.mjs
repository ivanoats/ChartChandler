// Schema only. The Python authority additionally enforces execution policy.
import Ajv2020 from "ajv/dist/2020.js";
import {readFileSync} from "node:fs";
const schema = JSON.parse(readFileSync(new URL("../spec/mapspec.schema.json", import.meta.url)));
const valid = new Ajv2020({strict:true}).compile(schema);
const overlay = JSON.parse(readFileSync(new URL("../spec/v0.2/mapspec.overlay.json", import.meta.url)));
const reviewed = new Ajv2020({strict:true}).compile({...schema, properties:{...schema.properties, ...overlay},
  required:[...schema.required, "reviewed_proposal"]});
const cases = JSON.parse(readFileSync(0,"utf8"));
console.log(JSON.stringify(cases.map(item => item?.version === "0.2" ? reviewed(item) : valid(item))));
