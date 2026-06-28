import Vue from 'vue'
import {
  Button, Form, FormItem, Input, Message, Container,
  Header, Aside, Main, Menu, Submenu, MenuItemGroup, MenuItem,
  Breadcrumb, BreadcrumbItem, Table, TableColumn, Row, Col,
  Pagination, Dialog, Tag, Option, Select, MessageBox, Tree, Cascader,
  Tabs, TabPane, Card, Alert, Steps, Step, CheckboxGroup, Checkbox, Upload,
  Timeline, TimelineItem, Dropdown, DropdownMenu, DropdownItem, RadioGroup,
  RadioButton, Switch, Progress, Divider, Empty, Descriptions, DescriptionsItem,
  Badge, Tooltip, Loading
} from 'element-ui'

import TreeTable from 'vue-table-with-tree-grid'
import VueQuillEditor from 'vue-quill-editor'

import 'element-ui/lib/theme-chalk/index.css'
import 'quill/dist/quill.core.css'
import 'quill/dist/quill.snow.css'
import 'quill/dist/quill.bubble.css'

Vue.use(Button)
Vue.use(Form)
Vue.use(FormItem)
Vue.use(Input)
Vue.use(Container)
Vue.use(Header)
Vue.use(Aside)
Vue.use(Main)
Vue.use(Menu)
Vue.use(Submenu)
Vue.use(MenuItemGroup)
Vue.use(MenuItem)
Vue.use(Breadcrumb)
Vue.use(BreadcrumbItem)
Vue.use(Table)
Vue.use(TableColumn)
Vue.use(Row)
Vue.use(Col)
Vue.use(Pagination)
Vue.use(Dialog)
Vue.use(Tag)
Vue.use(Option)
Vue.use(Select)
Vue.use(Tree)
Vue.use(Cascader)
Vue.use(Tabs)
Vue.use(TabPane)
Vue.use(Card)
Vue.use(Alert)
Vue.use(Step)
Vue.use(Steps)
Vue.use(CheckboxGroup)
Vue.use(Checkbox)
Vue.use(Upload)
Vue.use(Timeline)
Vue.use(TimelineItem)
Vue.use(Dropdown)
Vue.use(DropdownMenu)
Vue.use(DropdownItem)
Vue.use(RadioGroup)
Vue.use(RadioButton)
Vue.use(Switch)
Vue.use(Progress)
Vue.use(Divider)
Vue.use(Empty)
Vue.use(Descriptions)
Vue.use(DescriptionsItem)
Vue.use(Badge)
Vue.use(Tooltip)

// Element UI 的 v-loading 指令。
// 如果不注册这里，页面里使用 v-loading 会出现：Failed to resolve directive: loading
Vue.use(Loading.directive)

// 你项目里原来使用 $msg，这里保留，兼容旧代码。
Vue.prototype.$msg = Message

// Element UI 官方常见写法是 $message，这里也挂上，兼容新页面。
Vue.prototype.$message = Message

// Loading 服务式调用，后续如果需要 this.$loading() 也可以直接使用。
Vue.prototype.$loading = Loading.service

Vue.prototype.$confirm = MessageBox.confirm
Vue.prototype.$alert = MessageBox.alert

Vue.component('tree-table', TreeTable)
Vue.use(VueQuillEditor)
