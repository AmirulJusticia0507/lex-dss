module.exports = {
  root: true,
  env: {
    browser: true,
    es2022: true,
    node: true,
  },
  extends: ['eslint:recommended', 'plugin:vue/vue3-essential'],
  rules: {
    // Vue SFC template references are not consistently recognized as JS uses
    // by the installed ESLint parser, so this rule reports false positives.
    'no-unused-vars': 'off',
    'vue/multi-word-component-names': 'off',
  },
  parserOptions: {
    ecmaVersion: 'latest',
    sourceType: 'module',
  },
}
