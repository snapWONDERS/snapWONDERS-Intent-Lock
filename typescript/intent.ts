//
// snapWONDERS Intent Lock — lock the intent of a function to its code
//
// Copyright (c) 2026 Golden Software Engineers Pty Ltd (snapWONDERS). MIT Licensed — see LICENSE.
// Author: Kenneth Springer @ snapWONDERS <kenneth@snapwonders.com> (https://kennethbspringer.au)
//

export type Contract = { intent: string; invariants?: string[] };

/** Standard (TC39) method decorator: attaches the contract to the method. Classes and methods only. */
export function intent(contract: Contract) {
  return function <T extends Function>(method: T, _context: ClassMethodDecoratorContext): T {
    (method as any).intentContract = contract;
    return method;
  };
}
