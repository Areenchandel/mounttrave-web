# HTTPS address for the API. CloudFront reaches the server through a "VPC origin", a private connection inside AWS,
# so passwords never cross the open internet unencrypted.
resource "aws_cloudfront_vpc_origin" "server" {
  vpc_origin_endpoint_config {
    name                   = "mounttrave"
    arn                    = aws_instance.server.arn
    http_port              = 80
    https_port             = 443
    origin_protocol_policy = "http-only"

    origin_ssl_protocols {
      items    = ["TLSv1.2"]
      quantity = 1
    }
  }

  depends_on = [aws_internet_gateway.main]
}

data "aws_cloudfront_cache_policy" "off" {
  name = "Managed-CachingDisabled"
}

data "aws_cloudfront_origin_request_policy" "everything" {
  name = "Managed-AllViewer" # also the headers that WebSockets need
}

# trivy:ignore:AWS-0011 The web firewall (WAF) is charged monthly
resource "aws_cloudfront_distribution" "api" {
  #checkov:skip=CKV_AWS_68:The web firewall (WAF) is charged monthly
  #checkov:skip=CKV2_AWS_47:The web firewall (WAF) is charged monthly
  #checkov:skip=CKV_AWS_174:The free *.cloudfront.net name comes with a fixed TLS policy
  #checkov:skip=CKV2_AWS_42:No own domain
  #checkov:skip=CKV_AWS_86:The API writes its own request log
  #checkov:skip=CKV_AWS_310:One server, so there is nothing to switch to
  #checkov:skip=CKV_AWS_305:An API has no start page
  #checkov:skip=CKV_AWS_374:Open to every country
  #checkov:skip=CKV2_AWS_32:JSON answers for another website; the website sets its own headers
  enabled             = true
  comment             = "MountTrave API"
  price_class         = "PriceClass_200" # includes India
  http_version        = "http2and3"
  is_ipv6_enabled     = true
  wait_for_deployment = false

  origin {
    origin_id   = "server"
    domain_name = aws_instance.server.private_dns

    vpc_origin_config {
      vpc_origin_id = aws_cloudfront_vpc_origin.server.id
    }
  }

  default_cache_behavior {
    target_origin_id         = "server"
    viewer_protocol_policy   = "https-only"
    allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods           = ["GET", "HEAD"]
    cache_policy_id          = data.aws_cloudfront_cache_policy.off.id
    origin_request_policy_id = data.aws_cloudfront_origin_request_policy.everything.id
    compress                 = true
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
  }
}
