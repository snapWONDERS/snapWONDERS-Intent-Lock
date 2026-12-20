export type Contract = { intent: string; invariants?: string[] };

/** Standard (TC39) method decorator: attaches the contract to the method. Classes and methods only. */
export function intent(contract: Contract) {
  return function <T extends Function>(method: T, _context: ClassMethodDecoratorContext): T {
    (method as any).intentContract = contract;
    return method;
  };
}
