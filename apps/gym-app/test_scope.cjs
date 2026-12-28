const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const source = file => readFileSync(__dirname + '/static/' + file, 'utf8');
for (const prefix of ['/', '/gym/']) {
  const handlers = {};
  const scope = 'https://nova.home.arpa' + prefix;
  const self = {registration: {scope}, addEventListener: (name, fn) => handlers[name] = fn};
  const paths = vm.runInNewContext(source('sw.js') + '\nshell', {URL, self, location: new URL(scope)});
  assert(paths.includes(prefix));
  assert(paths.includes(prefix + 'journal.js'));
  assert(paths.every(path => path.startsWith(prefix)));
  assert(!paths.includes(prefix + 'api/events'));
  handlers.fetch({request: {method: 'GET', url: scope + 'api/events'}, respondWith: assert.fail});
  if (prefix !== '/') handlers.fetch({request: {method: 'GET', url: 'https://nova.home.arpa/'}, respondWith: assert.fail});
}
assert.doesNotMatch(source('journal.js'), /(?:fetch|register)\(['"]\//);
assert.doesNotMatch(source('index.html'), /(?:href|src)="\//);
console.log('Gym shell and API scope checks passed');
