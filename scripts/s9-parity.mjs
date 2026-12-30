// Input contains the schemas as well as cases. No untrusted file selection.
import Ajv2020 from "ajv/dist/2020.js";
import {readFileSync} from "node:fs";
const corpus=JSON.parse(readFileSync(0,"utf8"));
const results=corpus.map(({schema, cases})=>{
  const check=new Ajv2020({strict:true}).compile(schema);
  return cases.map(value=>check(value));
});
console.log(JSON.stringify(results));
