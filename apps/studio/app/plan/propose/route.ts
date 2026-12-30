import {calculate} from "../calculate";

export function POST(request: Request) {
  return calculate(request, "proposals");
}
