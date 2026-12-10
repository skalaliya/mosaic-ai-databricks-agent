variable "environment" {
  type        = string
  description = "dev, test or prod"
}

variable "location" {
  type        = string
  default     = "australiaeast"
  description = "Kept in Australia for data residency"
}

variable "vnet_cidr" {
  type    = string
  default = "10.40.0.0/20"
}

variable "public_network_access" {
  type        = bool
  default     = false
  description = "Set true only in dev if you have no VPN/ExpressRoute path to the private endpoint"
}

variable "aoai_model_version" {
  type    = string
  default = "2024-11-20"
}

variable "aoai_capacity_ktpm" {
  type        = number
  default     = 50
  description = "Thousands of tokens per minute for the Azure OpenAI deployment"
}
