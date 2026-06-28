module.exports = {
  productionSourceMap: true,

  configureWebpack: {
    devtool: 'source-map'
  },

  devServer: {
    port: 8080,
    open: false,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:5000',
        changeOrigin: true
      }
    }
  }
}